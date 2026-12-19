\version "2.26.0"
% Gabarito da régua: anota o que o LilyPond IMPRIME (os símbolos, não os eventos).
% Independente de ly/captura.ly de propósito: é ele que diz se o conversor acertou.
% Uma linha JSON por símbolo na porta LY2MXML_GABARITO, no fim de cada \score.
#(define gab-porta (open-output-file (getenv "LY2MXML_GABARITO")))
#(define gab-p 0)
#(define gab-pautas (make-hash-table))
#(define gab-n 0)

#(define (gab-esc s)
   (apply string-append
     (map (lambda (c)
            (cond ((char=? c #\") "\\\"") ((char=? c #\\) "\\\\")
                  ((char<? c #\space) " ") (else (string c))))
          (string->list s))))
#(define (gab-json x)
   (cond ((string? x) (string-append "\"" (gab-esc x) "\""))
         ((boolean? x) (if x "true" "false"))
         ((integer? x) (number->string x))
         ((number? x) (format #f "\"~a\"" x))
         ((symbol? x) (format #f "\"~a\"" x))
         ((list? x) (string-append "[" (string-join (map gab-json x) ",") "]"))
         (else (gab-json (format #f "~a" x)))))
#(define (gab-linha . kv)
   (display "{" gab-porta)
   (let loop ((r kv) (primeiro #t))
     (if (pair? r)
         (begin (if (not primeiro) (display "," gab-porta))
                (format gab-porta "\"~a\":~a" (car r) (gab-json (cadr r)))
                (loop (cddr r) #f))))
   (display "}\n" gab-porta))

#(define (gab-texto x)
   (cond ((string? x) x) ((markup? x) (markup->string x)) ((not x) "") (else (format #f "~a" x))))
#(define (gab-vivo? g) (and (ly:grob? g) (pair? (ly:grob-basic-properties g))))
% `stencil` é lido sem calcular (property-data): o desenho antes da hora derruba o LilyPond.
% Instante (semibreves) da coluna de um item ou da ponta de um spanner.
#(define (gab-quando item)
   (let* ((col (if (ly:grob? item) (ly:item-get-column item) #f))
          (w (if (ly:grob? col) (ly:grob-property col 'when #f) #f)))
     (if (ly:moment? w) (ly:moment-main w) 'nada)))
#(define (gab-graca item)
   (let* ((col (if (ly:grob? item) (ly:item-get-column item) #f))
          (w (if (ly:grob? col) (ly:grob-property col 'when #f) #f)))
     (if (ly:moment? w) (ly:moment-grace w) 0)))
#(define (gab-fim g) (gab-quando (ly:spanner-bound g RIGHT)))

% Barra de colcheia entre duas pautas: a direção das hastes dela só existe depois do espaçamento
% (perguntar antes derruba o LilyPond). Fica 0, "não medida".
#(define (gab-cruza? haste)
   (let* ((b (ly:grob-object haste 'beam #f))
          (arr (if (ly:grob? b) (ly:grob-object b 'stems #f) #f))
          (pautas (if arr (map (lambda (s) (ly:grob-object s 'staff-symbol #f)) (ly:grob-array->list arr)) '())))
     (and (pair? pautas) (any (lambda (s) (not (eq? s (car pautas)))) (cdr pautas)))))

% Hastes de um Beam que têm nota (as das pausas debaixo da barra ficam de fora).
#(define (gab-hastes g)
   (let ((arr (ly:grob-object g 'stems #f)))
     (if arr
         (filter (lambda (h) (let ((cs (ly:grob-object h 'note-heads #f)))
                               (and cs (pair? (ly:grob-array->list cs)))))
                 (ly:grob-array->list arr))
         '())))

#(define (gab-visivel? g)
   (and (ly:grob-property-data g 'stencil) (not (eq? #t (ly:grob-property-data g 'transparent)))))
#(define (gab-acid? a)
   (and (gab-vivo? a) (or (not (ly:grob-object a 'tie #f)) (eq? #t (ly:grob-property a 'forced #f)))))
#(define (gab-pontos g)
   (let ((d (ly:grob-object g 'dot #f)))
     (if (gab-vivo? d) (let ((c (ly:grob-property d 'dot-count 0))) (if (integer? c) c 0)) 0)))

#(define (gab-emitir n g t gr c pauta)
   (define (sai . extra)
     (apply gab-linha "s" n "p" gab-p "t" t "g" gr "c" c "pauta" pauta extra))
   (case n
     ((NoteHead)
      (let* ((ev (event-cause g)) (p (if ev (ly:event-property ev 'pitch #f) #f))
             (a (ly:grob-object g 'accidental-grob #f)) (h (ly:grob-object g 'stem #f)))
        (if (ly:pitch? p)
            (sai "nota" (ly:pitch-notename p) "oit" (ly:pitch-octave p) "alt" (* 2 (ly:pitch-alteration p))
                 ;; O da nota que chega ligada o LilyPond apaga depois (só sai em linha nova).
                 "acid" (gab-acid? a)
                 "aciddir" (if (gab-acid? a) (ly:grob-property a 'alteration 0) 0)
                 "haste" (if (and (gab-vivo? h) (>= (ly:grob-property g 'duration-log 0) 1)
                                  (ly:grob-property-data h 'stencil) (not (gab-cruza? h)))
                             (ly:grob-property h 'direction 0) 0)
                 "log" (let ((d (ly:event-property ev 'duration #f)))
                         (if (ly:duration? d) (ly:duration-log d) (ly:grob-property g 'duration-log 0)))
                 "pontos" (gab-pontos g)
                 "lig" (and (ly:grob-object g 'tie #f) #t)))))
     ((Rest) (if (gab-visivel? g)
                 (sai "log" (ly:grob-property g 'duration-log 0) "pontos" (gab-pontos g))))
     ((MultiMeasureRest) (if (gab-visivel? g) (sai "fim" (gab-fim g))))
     ((TimeSignature) (if (gab-visivel? g) (sai "fracao" (format #f "~a" (ly:grob-property g 'fraction #f)))))
     ((TupletNumber)
      (let ((b (ly:grob-object g 'bracket #f)) (ev (event-cause g)))
        (if (gab-vivo? b)
            (sai "ini" (gab-quando (ly:spanner-bound b LEFT)) "fim" (gab-fim b) "visivel" (gab-visivel? g)
                 "n" (if ev (ly:event-property ev 'denominator 0) 0)))))
     ((SustainPedal SostenutoPedal UnaCordaPedal)
      (if (gab-visivel? g) (sai "texto" (gab-texto (ly:grob-property g 'text "")))))
     ((PianoPedalBracket) (if (gab-visivel? g) (sai "fim" (gab-fim g))))
     ((OttavaBracket) (sai "fim" (gab-fim g) "dir" (ly:grob-property g 'direction 1)))
     ((StemTremolo) (sai "n" (ly:grob-property g 'flag-count 0)))
     ((Beam) (let ((gap (ly:grob-property g 'gap-count 0)) (hs (gab-hastes g)))
               ;; Barra em semínima, mínima ou semibreve é sempre de trêmulo, mesmo sem vão.
               (if (and (pair? hs) (<= (ly:grob-property (car hs) 'duration-log 3) 2)) (set! gap (max gap 1)))
               (sai "gap" (if (number? gap) gap 0) "fim" (gab-fim g)
                    "gs" (if (pair? hs) (gab-graca (car hs)) 0)
                    "ts" (map gab-quando hs))))
     ((DynamicText TextScript MetronomeMark JumpScript SegnoMark CodaMark SectionLabel
       RehearsalMark TextMark Fingering MultiMeasureRestText)
      (if (gab-visivel? g) (sai "texto" (gab-texto (ly:grob-property g 'text "")))))
     ((Hairpin) (if (gab-visivel? g) (sai "dir" (ly:grob-property g 'grow-direction 0) "fim" (gab-fim g))))
     ((Slur PhrasingSlur TrillSpanner DynamicTextSpanner VoltaBracket)
      (if (or (eq? n 'VoltaBracket) (gab-visivel? g))
          (sai "fim" (gab-fim g) "texto" (gab-texto (ly:grob-property g 'text "")))))
     ((Script MultiMeasureRestScript) (let ((ev (event-cause g)))
                 (sai "nome" (gab-texto (if ev (ly:event-property ev 'articulation-type "") "")))))
     ((Arpeggio) (sai))
     ((BarLine) (let ((gl (ly:grob-property g 'glyph #f))) (if (string? gl) (sai "glifo" gl))))
     ((KeySignature) (sai "alts" (map (lambda (a) (list (if (pair? (car a)) (cdar a) (car a)) (* 2 (cdr a))))
                                      (ly:grob-property g 'alteration-alist '()))))
     ((Clef) (sai "glifo" (ly:grob-property g 'glyph "") "pos" (ly:grob-property g 'staff-position 0)))))

#(define (gab-score ctx)
   (set! gab-p (1+ gab-p)) (set! gab-n 0) (set! gab-pautas (make-hash-table))
   (let ((itens '()))
     (make-engraver
      (acknowledgers
       ((grob-interface eng g fonte)
        (let* ((n (grob::name g)))
          (if (memq n '(NoteHead StemTremolo Beam DynamicText TextScript MetronomeMark JumpScript SegnoMark
                        CodaMark SectionLabel RehearsalMark TextMark Fingering Hairpin Slur PhrasingSlur
                        TrillSpanner DynamicTextSpanner VoltaBracket Script Arpeggio BarLine KeySignature Clef
                        Rest MultiMeasureRest TimeSignature TupletNumber SustainPedal SostenutoPedal
                        UnaCordaPedal PianoPedalBracket OttavaBracket MultiMeasureRestText
                        MultiMeasureRestScript))
              (let* ((fc (ly:translator-context fonte))
                     (st (if fc (ly:context-find fc 'Staff) #f))
                     (mom (ly:context-current-moment ctx)))
                (set! itens (cons (list n g (ly:moment-main mom) (ly:moment-grace mom)
                                        (ly:context-property ctx 'currentBarNumber 1)
                                        (if st (hashq-ref gab-pautas st 0) 0))
                                  itens)))))))
      ((finalize eng)
       (for-each (lambda (i) (if (gab-vivo? (cadr i)) (apply gab-emitir i))) (reverse itens))
       (gab-linha "s" "fim" "p" gab-p "t" (ly:moment-main (ly:context-current-moment ctx)))
       (force-output gab-porta)))))
#(define (gab-staff ctx)
   (set! gab-n (1+ gab-n))
   (hashq-set! gab-pautas ctx gab-n)
   (make-engraver
    ((initialize eng)
     (gab-linha "s" "pauta" "p" gab-p "pauta" gab-n "t" (ly:moment-main (ly:context-current-moment ctx))))))

\layout {
  \context { \Score \consists #gab-score }
  \context { \Staff \consists #gab-staff }
}

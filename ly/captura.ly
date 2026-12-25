\version "2.26.0"
% ly/captura.ly — captura de eventos para o ly2mxml (passo 02: esqueleto).
% O envelope gerado por scripts/ly2json.sh inclui este arquivo antes do .ly
% do usuário. Os engravers de verdade entram nos passos 03 a 05; por enquanto
% só sai o cabeçalho, uma linha por partitura (\score) e o fim.

% Porta onde as linhas JSONL são escritas. O caminho vem da variável de
% ambiente LY2MXML_EVENTOS (ver scripts/ly2json.sh). Sem a variável, escreve
% em stderr, para testar à mão. Cada linha sai na hora (buffer de linha),
% mesmo se o LilyPond morrer no meio.
#(define captura-porta
   (let ((caminho (getenv "LY2MXML_EVENTOS")))
     (if caminho
         (let ((p (open-output-file caminho)))
           (setvbuf p 'line)
           p)
         (current-error-port))))

% Escapa uma string para JSON (aspas, barra e controles).
#(define (json-escape s)
   (let ((n (string-length s)))
     (let loop ((i 0) (partes '()))
       (if (>= i n)
           (apply string-append (reverse partes))
           (let ((ch (string-ref s i)))
             (cond ((char=? ch #\") (loop (1+ i) (cons "\\\"" partes)))
                   ((char=? ch #\\) (loop (1+ i) (cons "\\\\" partes)))
                   ((char=? ch #\newline) (loop (1+ i) (cons "\\n" partes)))
                   ((char=? ch #\return) (loop (1+ i) (cons "\\r" partes)))
                   ((char=? ch #\tab) (loop (1+ i) (cons "\\t" partes)))
                   ((char<? ch #\space)
                    (loop (1+ i) (cons (format #f "\\u~4,'0x" (char->integer ch)) partes)))
                   (else (loop (1+ i) (cons (string ch) partes)))))))))

% Junta strings com um separador (evita depender de módulo extra).
#(define (json-juntar partes sep)
   (if (null? partes)
       ""
       (let loop ((resto (cdr partes)) (acc (car partes)))
         (if (null? resto)
             acc
             (loop (cdr resto) (string-append acc sep (car resto)))))))

% Marca uma alist como objeto JSON. Sem o marcador não dá para distinguir
% lista (array) de alist (objeto): (objeto '((tipo . "nota") ...)).
#(define (objeto alist) (cons '@objeto alist))

#(define (json-objeto alist)
   (string-append
    "{"
    (json-juntar
     (map (lambda (par)
            (string-append (json (symbol->string (car par))) ":" (json (cdr par))))
          alist)
     ",")
    "}"))

% Serializa um valor para JSON. Racional exato vira string entre aspas, mas
% só quem decide isso é (fracao x): aqui o racional já chega como string.
% Inteiros (c, fig, voz, etc.) ficam números. '() vira [].
#(define (json x)
   (cond ((string? x) (string-append "\"" (json-escape x) "\""))
         ((boolean? x) (if x "true" "false"))
         ((integer? x) (number->string x))
         ((rational? x) (string-append "\"" (format #f "~a" x) "\""))
         ((null? x) "[]")
         ((and (pair? x) (eq? (car x) '@objeto)) (json-objeto (cdr x)))
         ((list? x) (string-append "[" (json-juntar (map json x) ",") "]"))
         ((pair? x) (string-append "[" (json (car x)) "," (json (cdr x)) "]"))
         ((symbol? x) (if (eq? x 'null) "null" (string-append "\"" (symbol->string x) "\"")))
         (else (error "json: tipo nao suportado" x))))

% Formata um tempo exato (racional na unidade semibreve) como string de
% fração: "0", "3/4", "-1/16". É o que vai no JSON (ver passo 01).
#(define (fracao x) (format #f "~a" x))

% Escreve uma linha JSONL na porta da captura.
#(define (emitir campos)
   (display (json (objeto campos)) captura-porta)
   (display "\n" captura-porta))

% Campos de tempo de um contexto: t (momento principal), g (apojatura),
% c (número do compasso) e pos (posição no compasso). Usado pelos engravers
% dos passos 03 e 04; já fica pronto aqui.
#(define (campos-tempo ctx)
   (let* ((mom (ly:context-current-moment ctx))
          (t (ly:moment-main mom))
          (g (ly:moment-grace mom))
          (c (ly:context-property ctx 'currentBarNumber 1))
          (pos-obj (ly:context-property ctx 'measurePosition (ly:make-moment 0)))
          (pos (if (ly:moment? pos-obj) (ly:moment-main pos-obj) pos-obj)))
     `((t . ,(fracao t)) (g . ,(fracao g)) (c . ,c) (pos . ,(fracao pos)))))

% Primeira linha do arquivo, uma vez só, quando este arquivo é carregado
% (antes do .ly do usuário, que vem depois no envelope).
#(emitir `((tipo . "cabecalho") (formato . 3) (lilypond . ,(lilypond-version))))

% Contadores por partitura (passo 03): voz e pauta recomeçam a cada `\score`.
% São zerados no `initialize` do engraver de `Score`, criado antes das pautas
% e das vozes da mesma partitura.
#(define captura-n-partitura 0)
#(define captura-n-voz 0)
#(define captura-n-pauta 0)
% Correção 02: número de cada nota da partitura, e de evento `note-event` para esse número. A linha
% `cabeca`, emitida no fim, usa o mesmo número para dizer como a nota foi impressa.
#(define captura-n-nota 0)
#(define captura-notas (make-hash-table))
#(define captura-vozes (make-hash-table))   % contexto `Voice` -> número da voz
% Correção 19: quando o `Score` não conta o tempo (polimetria: `\remove "Timing_translator"`
% no `Score`, `\consists` em cada `Staff`), os compassos vêm da `Staff` que conta: de
% preferência uma cuja fórmula dê a duração do compasso (no 18/16 contra 3/4, a do 3/4) e,
% entre iguais, a de menor número.
#(define captura-pauta-do-tempo #f)
% (`ly:context-find 'Timing` não serve: o `Score` se chama `Timing` mesmo sem o tradutor.)
#(define (captura-conta-tempo? ctx) (number? (ly:context-property ctx 'currentBarNumber #f)))
#(define (captura-formula-diz-o-compasso? ctx)
   (let ((f (ly:context-property ctx 'timeSignature #f))
         (ml (ly:context-property ctx 'measureLength #f)))
     (and (pair? f) ml
          (= (/ (car f) (cdr f)) (if (ly:moment? ml) (ly:moment-main ml) ml)))))
#(define (captura-procurar-pauta-do-tempo)
   (let ((achada (hash-fold (lambda (ctx n melhor)
                              (let ((chave (list (if (captura-formula-diz-o-compasso? ctx) 0 1) n)))
                                (if (and (captura-conta-tempo? ctx)
                                         (or (not melhor)
                                             (< (car chave) (car (cdr melhor)))
                                             (and (= (car chave) (car (cdr melhor)))
                                                  (< n (cadr (cdr melhor))))))
                                    (cons ctx chave)
                                    melhor)))
                            #f
                            captura-pautas)))
     (and achada (car achada))))
#(define (captura-contexto-do-tempo score)
   (if (captura-conta-tempo? score)
       score
       (begin
         ;; Procura de novo quando a fórmula da pauta escolhida deixa de dar o compasso (as
         ;; duas mãos trocam de fórmula no meio da peça).
         (if (not (and captura-pauta-do-tempo
                       (captura-formula-diz-o-compasso? captura-pauta-do-tempo)))
             (set! captura-pauta-do-tempo
                   (or (captura-procurar-pauta-do-tempo) captura-pauta-do-tempo)))
         (or captura-pauta-do-tempo score))))
% De contexto `Staff` para número da pauta. O engraver de pauta (passo 04)
% registra aqui; a voz consulta na hora do evento (segue o `\change Staff`).
% Pautas que não são `Staff` (RhythmicStaff, TabStaff...) não entram: a voz
% delas cai na pauta 0 (o passo 08 avisa).
#(define captura-pautas (make-hash-table))

% Número da pauta onde a voz está agora (0 se a pauta não foi registrada).
#(define (captura-pauta-de ctx)
   (let ((st (ly:context-find ctx 'Staff)))
     (if st (hashq-ref captura-pautas st 0) 0)))

% Campos comuns de um evento de voz: p, voz, pauta + t, g, c, pos.
#(define (campos-voz ctx voz)
   (append `((p . ,captura-n-partitura) (voz . ,voz)
             (pauta . ,(captura-pauta-de ctx)))
           (campos-tempo ctx)))

% Os campos de duração de uma nota, pausa ou pausa de compasso.
#(define (captura-duracao-campos dur)
   `((fig . ,(ly:duration-log dur))
     (pontos . ,(ly:duration-dot-count dur))
     (escala . ,(fracao (ly:duration-scale dur)))
     (dur . ,(fracao (ly:moment-main (ly:duration->moment dur))))))

% Verdade se alguma articulação da nota é ligadura de prolongamento.
% Cobre `<c~ e>`: só o dó tem o `tie-event` nas articulações.
#(define (captura-tem-ligadura? ev)
   (let ((arts (ly:event-property ev 'articulations)))
     (if (and (pair? arts)
              (any (lambda (a)
                     (let ((c (ly:event-property a 'class)))
                       (and (list? c) (member 'tie-event c))))
                   arts))
         #t
         #f)))

% Sinais escritos dentro do acorde (`<d-. a'>`) não chegam aos ouvintes da voz.
#(define (emitir-sinais-de-dentro ctx voz ev)
   (let ((arts (ly:event-property ev 'articulations '())))
     (for-each (lambda (a)
                 (let ((c (ly:event-property a 'class)))
                   (if (and (list? c) (memq 'articulation-event c))
                       (emitir-marca ctx voz "articulacao"
                                     `((nome . ,(captura-texto (ly:event-property a 'articulation-type))))))))
               (if (list? arts) arts '()))))

% Dedilhado escrito dentro do acorde (`<c-1 e-3>`).
#(define (captura-dedos ev)
   (let ((arts (ly:event-property ev 'articulations '())))
     (filter-map (lambda (a)
                   (let ((c (ly:event-property a 'class)))
                     (and (list? c) (memq 'fingering-event c)
                          (let ((d (ly:event-property a 'digit #f)) (x (ly:event-property a 'text #f)))
                            (cond (d (format #f "~a" d)) (x (captura-texto x)) (else #f))))))
                 (if (list? arts) arts '()))))

#(define (captura-numerar-nota ev)
   (set! captura-n-nota (1+ captura-n-nota))
   (hashq-set! captura-notas ev captura-n-nota)
   captura-n-nota)

#(define (emitir-nota ctx voz ev lig-acorde)
   (let ((pitch (ly:event-property ev 'pitch)))

     (if (not (ly:pitch? pitch))
         ;; Percussão (`drum-type`): sem altura, não entra no MusicXML.
         (emitir `((tipo . "aviso") (p . ,captura-n-partitura)
                   (t . ,(fracao (ly:moment-main (ly:context-current-moment ctx))))
                   (texto . "nota sem altura (percussao?) ignorada")))
         (let* ((dur (ly:event-property ev 'duration))
                (mom (ly:context-current-moment ctx))
                (em-graca (not (zero? (ly:moment-grace mom))))
                (def-flag (ly:context-grob-definition ctx 'Flag))
                (cortada (equal? "grace"
                                 (assoc-get 'stroke-style (if (pair? def-flag) def-flag '()) #f)))
                (base (append `((tipo . "nota") (n . ,(captura-numerar-nota ev)))
                              (campos-voz ctx voz)
                              `((altura . ,(objeto `((oitava . ,(ly:pitch-octave pitch))
                                                    (nota . ,(ly:pitch-notename pitch))
                                                    (alt . ,(fracao (ly:pitch-alteration pitch))))))
                                (midi . ,(+ 60 (ly:pitch-semitones pitch))))
                              (captura-duracao-campos dur)
                              `((dedos . ,(captura-dedos ev)))
                              `((lig . ,(if (or lig-acorde (captura-tem-ligadura? ev)) #t #f))))))
           ;; `barra` só aparece como true, na apojatura cortada
           ;; (`\acciaccatura`, `\slashedGrace`); ver passo 01.
           (emitir (if (and em-graca cortada)
                       (append base `((barra . #t)))
                       base))))))

#(define (emitir-pausa ctx voz ev)
   (emitir (append `((tipo . "pausa"))
                   (campos-voz ctx voz)
                   (captura-duracao-campos (ly:event-property ev 'duration)))))

#(define (emitir-pausa-compasso ctx voz ev)
   (emitir (append `((tipo . "pausa-compasso"))
                   (campos-voz ctx voz)
                   (captura-duracao-campos (ly:event-property ev 'duration)))))

#(define (emitir-quialtera ctx voz ev)
   (if (= (ly:event-property ev 'span-direction) -1)
       ;; No início, o evento guarda a escala (2 e 3 numa tercina);
       ;; a razão impressa é o inverso: 3/2.
       (emitir (append `((tipo . "quialtera"))
                       (campos-voz ctx voz)
                       `((dir . "inicio")
                         (num . ,(ly:event-property ev 'denominator))
                         (den . ,(ly:event-property ev 'numerator)))))
       (emitir (append `((tipo . "quialtera"))
                       (campos-voz ctx voz)
                       `((dir . "fim") (num . null) (den . null))))))

% Linha de aviso: a captura avisa sem interromper (o leitor repassa ao usuário).
#(define (captura-aviso ctx texto)
   (emitir `((tipo . "aviso") (p . ,captura-n-partitura)
             (t . ,(fracao (ly:moment-main (ly:context-current-moment ctx))))
             (texto . ,texto))))

% Passo 18 (notação): texto de um markup ou string, e linhas de marca da voz.
#(define (captura-texto x)
   (cond ((string? x) x)
         ((symbol? x) (symbol->string x))
         ((markup? x) (markup->string x))
         (else (format #f "~a" x))))

#(define (emitir-marca ctx voz tipo extras)
   (emitir (append `((tipo . ,tipo)) (campos-voz ctx voz) extras)))

% O mesmo evento chega a todas as vozes (andamento, por exemplo): emite uma vez só por
% partitura, com esta chave.
#(define captura-vistos (make-hash-table))
#(define (captura-primeira-vez? chave)
   (if (hash-ref captura-vistos chave #f)
       #f
       (begin (hash-set! captura-vistos chave #t) #t)))

#(define (captura-dir ev)
   (if (= (ly:event-property ev 'span-direction) -1) "inicio" "fim"))

% `metronome-count` é um número ou um par (60 . 80); `tempo-unit` é uma duração.
#(define (emitir-andamento ctx voz ev)
   (let* ((bpm (ly:event-property ev 'metronome-count #f))
          (unidade (ly:event-property ev 'tempo-unit #f))
          (texto (ly:event-property ev 'text #f))
          (texto (if texto (captura-texto texto) ""))
          (t (fracao (ly:moment-main (ly:context-current-moment ctx))))
          (bpm-json (cond ((pair? bpm) (list (car bpm) (cdr bpm)))
                          ((number? bpm) bpm)
                          (else 'null))))
     (if (captura-primeira-vez? (list 'andamento t texto bpm))
         (emitir `((tipo . "andamento") (p . ,captura-n-partitura) (t . ,t)
                   (texto . ,texto) (bpm . ,bpm-json)
                   (unidade . ,(if (ly:duration? unidade)
                                   (objeto `((fig . ,(ly:duration-log unidade))
                                             (pontos . ,(ly:duration-dot-count unidade))))
                                   'null)))))))

% Engraver de `Voice` (passo 03): linhas `voz`, `nota`, `pausa`,
% `pausa-compasso` e `quialtera`. As notas esperam até o
% `stop-translation-timestep` porque, num acorde ligado `<g b>2~`, o
% `tie-event` do acorde chega depois das notas, solto na voz.
#(define (captura-voz ctx)
   (set! captura-n-voz (1+ captura-n-voz))
   (hashq-set! captura-vozes ctx captura-n-voz)
   (let ((voz captura-n-voz)
         (notas '())
         (lig-acorde #f))
     (make-engraver
      ((initialize eng)
       (emitir `((tipo . "voz") (p . ,captura-n-partitura) (voz . ,voz)
                (id . ,(ly:context-id ctx))
                (pauta . ,(captura-pauta-de ctx))
                (t . ,(fracao (ly:moment-main (ly:context-current-moment ctx)))))))
      (listeners
       ((note-event eng ev) (set! notas (cons ev notas)))
       ((tie-event eng ev) (set! lig-acorde #t))
       ((rest-event eng ev) (emitir-pausa ctx voz ev) (emitir-sinais-de-dentro ctx voz ev))
       ((multi-measure-rest-event eng ev) (emitir-pausa-compasso ctx voz ev))
       ((tuplet-span-event eng ev) (emitir-quialtera ctx voz ev))
       ;; Passo 18: notação (articulações, dinâmica, ligaduras de expressão, pedal...).
       ((articulation-event eng ev)
        (emitir-marca ctx voz "articulacao"
                      `((nome . ,(captura-texto (ly:event-property ev 'articulation-type))))))
       ((multi-measure-articulation-event eng ev)      ; fermata numa pausa de compasso
        (emitir-marca ctx voz "articulacao"
                      `((nome . ,(captura-texto (ly:event-property ev 'articulation-type))))))
       ((arpeggio-event eng ev) (emitir-marca ctx voz "articulacao" '((nome . "arpeggio"))))
       ((fingering-event eng ev)
        (emitir-marca ctx voz "dedo" `((digito . ,(ly:event-property ev 'digit)))))
       ((text-script-event eng ev)
        (emitir-marca ctx voz "texto" `((texto . ,(captura-texto (ly:event-property ev 'text))))))
       ((absolute-dynamic-event eng ev)
        (emitir-marca ctx voz "dinamica" `((texto . ,(captura-texto (ly:event-property ev 'text))))))
       ((crescendo-event eng ev)
        (emitir-marca ctx voz "hairpin" `((forma . "cresc") (dir . ,(captura-dir ev)))))
       ((decrescendo-event eng ev)
        (emitir-marca ctx voz "hairpin" `((forma . "decresc") (dir . ,(captura-dir ev)))))
       ((slur-event eng ev)
        (emitir-marca ctx voz "expressao" `((nome . "slur") (dir . ,(captura-dir ev)))))
       ((phrasing-slur-event eng ev)
        (emitir-marca ctx voz "expressao" `((nome . "frase") (dir . ,(captura-dir ev)))))
       ((sustain-event eng ev)
        (emitir-marca ctx voz "pedal" `((nome . "sustain") (dir . ,(captura-dir ev)))))
       ((sostenuto-event eng ev)
        (emitir-marca ctx voz "pedal" `((nome . "sostenuto") (dir . ,(captura-dir ev)))))
       ((una-corda-event eng ev)
        (emitir-marca ctx voz "pedal" `((nome . "unacorda") (dir . ,(captura-dir ev)))))
       ((tempo-change-event eng ev) (emitir-andamento ctx voz ev))
       ;; Passo 14: o tremolo sai como notas simples (a fase 5 trata do símbolo).
       ((tremolo-event eng ev) (captura-aviso ctx "tremolo escrito como nota simples"))
       ((tremolo-span-event eng ev)
        (if (= (ly:event-property ev 'span-direction) -1)
            (captura-aviso ctx "tremolo escrito como notas simples"))))
      ((stop-translation-timestep eng)
       (for-each (lambda (ev) (emitir-nota ctx voz ev lig-acorde) (emitir-sinais-de-dentro ctx voz ev))
                 (reverse notas))
       (set! notas '())
       (set! lig-acorde #f)))))

% Campos de tempo de um contexto de pauta: p + t, g, c, pos.
#(define (campos-pauta ctx pauta)
   (append `((p . ,captura-n-partitura) (pauta . ,pauta))
           (campos-tempo ctx)))

% Altura de `tonic` como objeto JSON. Sem `tonic` válido, vale dó.
#(define (captura-tonica pitch)
   (if (ly:pitch? pitch)
       (objeto `((oitava . ,(ly:pitch-octave pitch))
                 (nota . ,(ly:pitch-notename pitch))
                 (alt . ,(fracao (ly:pitch-alteration pitch)))))
       (objeto `((oitava . 0) (nota . 0) (alt . "0")))))

% `keyAlterations` como lista de [nota, alt] ou, se a alteração vem presa a
% uma oitava (`((oitava . nota) . alt)`), [nota, alt, oitava].
#(define (captura-alteracoes alts)
   (map (lambda (a)
          (let ((chave (car a)) (alt (fracao (cdr a))))
            (if (pair? chave)
                (list (cdr chave) alt (car chave))
                (list chave alt))))
        (if (list? alts) alts '())))

% Engraver de `Staff` (passo 04): linhas `pauta`, `clave`, `armadura` e
% `fim-pauta`. Clave e armadura saem das propriedades do contexto, e só
% quando mudam (cobre `\clef`, `\key` e os `\set` diretos de arquivos antigos).
#(define (captura-pauta ctx)
   (set! captura-n-pauta (1+ captura-n-pauta))
   (let ((pauta captura-n-pauta)
         (clave-ant #f)
         (arm-ant #f)
         (avisou-formula #f)
         (ottava-ant 0)
         (estilo-ant #f))
     ;; O registro tem de vir já no initialize: a voz consulta a tabela no
     ;; primeiro evento.
     (hashq-set! captura-pautas ctx pauta)
     (make-engraver
      ((initialize eng)
       (emitir `((tipo . "pauta") (p . ,captura-n-partitura) (pauta . ,pauta)
                 (id . ,(ly:context-id ctx))
                 (contexto . ,(symbol->string (ly:context-name ctx)))
                 (t . ,(fracao (ly:moment-main (ly:context-current-moment ctx)))))))
      ((process-music eng)
       (let* ((glifo (ly:context-property ctx 'clefGlyph))
              (posicao (ly:context-property ctx 'clefPosition))
              (transp (ly:context-property ctx 'clefTransposition 0))
              (transp (if (integer? transp) transp 0))
              (clave (list glifo posicao transp))
              (tonic (ly:context-property ctx 'tonic))
              (alts (ly:context-property ctx 'keyAlterations))
              (arm (list tonic alts))
              (score (ly:context-find ctx 'Score))
              (formula-pauta (ly:context-property ctx 'timeSignature))
              (formula-score (and score (ly:context-property (captura-contexto-do-tempo score)
                                                             'timeSignature))))
         ;; Passo 18: `\ottava` (middleCOffset em múltiplos de 7) e o estilo da fórmula.
         (let* ((off (ly:context-property ctx 'middleCOffset 0))
                (n (if (and (integer? off) (zero? (remainder off 7))) (- (quotient off 7)) 0)))
           (if (not (= n ottava-ant))
               (begin
                 (set! ottava-ant n)
                 (emitir (append `((tipo . "ottava"))
                                 (campos-pauta ctx pauta)
                                 `((n . ,n)))))))
         (let* ((def (ly:context-grob-definition ctx 'TimeSignature))
                (estilo (assoc-get 'style (if (pair? def) def '()) 'C))
                (estilo (if (symbol? estilo) (symbol->string estilo) "C")))
           (if (not (equal? estilo estilo-ant))
               (begin
                 (set! estilo-ant estilo)
                 (emitir (append `((tipo . "estilo-formula"))
                                 (campos-pauta ctx pauta)
                                 `((estilo . ,estilo)))))))
         (if (and (string? glifo) (not (equal? clave clave-ant)))
             (begin
               (set! clave-ant clave)
               (emitir (append `((tipo . "clave"))
                               (campos-pauta ctx pauta)
                               `((glifo . ,glifo) (posicao . ,posicao)
                                 (transp . ,transp))))))
         (if (not (equal? arm arm-ant))
             (begin
               (set! arm-ant arm)
               (emitir (append `((tipo . "armadura"))
                               (campos-pauta ctx pauta)
                               `((tonica . ,(captura-tonica tonic))
                                 (alteracoes . ,(captura-alteracoes alts)))))))
         ;; Polimetria: a captura lê a fórmula no Score e perderia a da pauta.
         (if (and (not avisou-formula)
                  (pair? formula-pauta) (pair? formula-score)
                  (not (equal? formula-pauta formula-score)))
             (begin
               (set! avisou-formula #t)
               (emitir `((tipo . "aviso") (p . ,captura-n-partitura)
                         (t . ,(fracao (ly:moment-main (ly:context-current-moment ctx))))
                         (texto . "formula de compasso diferente por pauta (polimetria) nao tratada")))))))
      ((finalize eng)
       (emitir `((tipo . "fim-pauta") (p . ,captura-n-partitura) (pauta . ,pauta)
                 (t . ,(fracao (ly:moment-main (ly:context-current-moment ctx))))))))))

% Um comando de `repeatCommands` para JSON: símbolo vira ["start-repeat"],
% `(volta "1.")` vira ["volta","1."] e `(volta #f)` vira ["volta",false].
% Um markup no lugar do texto da casa vira texto puro.
#(define (captura-comando-repeticao cmd)
   (cond ((symbol? cmd) (list (symbol->string cmd)))
         ((pair? cmd)
          (map (lambda (x)
                 (cond ((symbol? x) (symbol->string x))
                       ((or (string? x) (boolean? x) (number? x)) x)
                       ((markup? x) (markup->string x))
                       (else (format #f "~a" x))))
               cmd))
         (else (list (format #f "~a" cmd)))))

% Correção 02: como cada nota foi impressa. Os símbolos (grobs) só estão completos no fim da
% partitura; por isso o engraver de `Score` guarda as cabeças de nota e as descreve no `finalize`.
#(define (captura-vivo? g) (and (ly:grob? g) (pair? (ly:grob-basic-properties g))))

% Barra de colcheia entre duas pautas: a direção das hastes só existe depois do espaçamento, e
% perguntar antes derruba o LilyPond.
#(define (captura-entre-pautas? feixe)
   (let* ((arr (ly:grob-object feixe 'stems #f))
          (pautas (if arr
                      (map (lambda (h) (ly:grob-object h 'staff-symbol #f)) (ly:grob-array->list arr))
                      '())))
     (and (pair? pautas) (any (lambda (s) (not (eq? s (car pautas)))) (cdr pautas)))))

#(define (emitir-cabeca p grob feixes)
   (let* ((ev (event-cause grob))
          (n (and ev (hashq-ref captura-notas ev #f)))
          (acid (ly:grob-object grob 'accidental-grob #f))
          (haste (ly:grob-object grob 'stem #f))
          (haste (and (captura-vivo? haste) haste))
          (feixe (and haste (ly:grob-object haste 'beam #f)))
          (feixe (and (captura-vivo? feixe) feixe))
          (trem (and haste (ly:grob-object haste 'tremolo-flag #f)))
          ;; O acidente da nota que chega ligada só sai se a ligadura quebrar a linha.
          (impresso (and (captura-vivo? acid)
                         (or (not (ly:grob-object acid 'tie #f))
                             (eq? #t (ly:grob-property acid 'forced #f)))))
          ;; Barra numa figura que não tem colchete (semínima, mínima, semibreve) é de trêmulo.
          (sem-colchete (and feixe (<= (ly:grob-property haste 'duration-log 2) 2)))
          (visivel (and haste (>= (ly:grob-property grob 'duration-log 0) 1)
                        (ly:grob-property-data haste 'stencil)
                        (not (and feixe (captura-entre-pautas? feixe)))))
          (beaming (if feixe (ly:grob-property haste 'beaming '()) '()))
          (quantos (lambda (x) (if (list? x) (length x) 0))))
     (if n
         (emitir `((tipo . "cabeca") (p . ,p) (n . ,n)
                   (acidente . ,(and impresso #t))
                   (cautela . ,(and impresso
                                    (eq? #t (ly:grob-property acid 'parenthesized #f))))
                   (haste . ,(if visivel (ly:grob-property haste 'direction 0) 0))
                   (feixe . ,(if feixe
                                 (or (hashq-ref feixes feixe #f)
                                     (let ((k (1+ (hash-count (const #t) feixes))))
                                       (hashq-set! feixes feixe k) k))
                                 0))
                   (barras . ,(if (pair? beaming)
                                  (list (quantos (car beaming)) (quantos (cdr beaming)))
                                  '(0 0)))
                   (vao . ,(if feixe (max (ly:grob-property feixe 'gap-count 0) (if sem-colchete 1 0)) 0))
                   (tremolo . ,(if (captura-vivo? trem) (ly:grob-property trem 'flag-count 0) 0)))))))

% Correção 07: os símbolos que não são notas, como impressos: instante, pauta e fim exatos.
#(define captura-simbolos
   '(DynamicText Hairpin DynamicTextSpanner TextScript MetronomeMark TextMark RehearsalMark SectionLabel
     JumpScript SegnoMark CodaMark TrillSpanner Slur PhrasingSlur TupletNumber SustainPedal
     SostenutoPedal UnaCordaPedal PianoPedalBracket OttavaBracket TimeSignature Rest
     MultiMeasureRestText Script))

#(define (captura-visivel? g)
   (and (ly:grob-property-data g 'stencil) (not (eq? #t (ly:grob-property-data g 'transparent)))))

#(define (captura-quando item)
   (let* ((col (and (ly:grob? item) (ly:item-get-column item)))
          (w (and (ly:grob? col) (ly:grob-property col 'when #f))))
     (if (ly:moment? w) (fracao (ly:moment-main w)) 'null)))
#(define (captura-quando-graca item)
   (let* ((col (and (ly:grob? item) (ly:item-get-column item)))
          (w (and (ly:grob? col) (ly:grob-property col 'when #f))))
     (if (ly:moment? w) (fracao (ly:moment-grace w)) "0")))

#(define (emitir-pausa-escondida p s)
   (emitir `((tipo . "simbolo") (p . ,p) (nome . "Rest") (t . ,(fracao (list-ref s 2)))
             (g . ,(fracao (list-ref s 3))) (pauta . ,(list-ref s 4)) (voz . ,(list-ref s 5))
             (fim . null) (fimg . "0") (texto . "") (lado . 0) (numero . 0) (cresce . 0)
             (bpm . null) (unidade . null))))

% `s` é a lista (nome grob t g pauta voz).
#(define (emitir-simbolo p s)
   (let* ((nome (car s)) (g (cadr s)) (ev (event-cause g))
          (prop (lambda (x) (if ev (ly:event-property ev x #f) #f)))
          (texto (case nome ((MetronomeMark) (prop 'text))
                   ((Script) (let ((a (prop 'articulation-type))) (and a (format #f "~a" a))))
                   (else (ly:grob-property g 'text #f))))
          ;; Com `tempoHideNote` a marca só vale para o MIDI: o texto impresso não tem o `=`.
          (bpm (and (eq? nome 'MetronomeMark)
                    (string-index (captura-texto (ly:grob-property g 'text "")) #\=)
                    (prop 'metronome-count))) (unidade (prop 'tempo-unit)) (dir (prop 'direction))
          (numero (case nome ((TupletNumber) (prop 'denominator)) ((OttavaBracket) (prop 'ottava-number))
                    (else #f))))
     ;; Só o que se vê; das pausas, ao contrário, só as escondidas (`\override Rest.stencil = ##f`).
     (if (if (eq? nome 'Rest) (not (captura-visivel? g)) (captura-visivel? g))
         (emitir `((tipo . "simbolo") (p . ,p) (nome . ,(symbol->string nome))
                   (t . ,(fracao (list-ref s 2))) (g . ,(fracao (list-ref s 3)))
                   (pauta . ,(list-ref s 4)) (voz . ,(list-ref s 5))
                   (fim . ,(if (ly:spanner? g) (captura-quando (ly:spanner-bound g RIGHT)) 'null))
                   (fimg . ,(if (ly:spanner? g) (captura-quando-graca (ly:spanner-bound g RIGHT)) "0"))
                   (texto . ,(if texto (captura-texto texto) ""))
                   (lado . ,(if (number? dir) dir 0))
                   (numero . ,(if (number? numero) numero 0))
                   (cresce . ,(if (eq? nome 'Hairpin) (ly:grob-property g 'grow-direction 0) 0))
                   (bpm . ,(cond ((pair? bpm) (list (car bpm) (cdr bpm))) ((number? bpm) bpm) (else 'null)))
                   (unidade . ,(if (ly:duration? unidade)
                                   (objeto `((fig . ,(ly:duration-log unidade))
                                             (pontos . ,(ly:duration-dot-count unidade))))
                                   'null)))))))

% Engraver de Score: partitura/fim (passo 02), zeramento dos contadores
% (passo 03) e a parte de tempo (passo 04): `compasso`, `formula`, `barra`,
% `repeticao` e os ouvintes de `volta`, `rep-inicio` e `rep-fim`.
% A propriedade capturaSoMidi (passo 05) marca o \score que só tinha \midi.
#(define (captura-score ctx)
   (set! captura-n-partitura (1+ captura-n-partitura))
   (let ((p captura-n-partitura)
         (compasso-ant #f)
         (pos-ant #f)
         (formula-ant #f)
         (metadados-emitidos #f)
         (cabecas '())
         (simbolos '()))
     (make-engraver
      (acknowledgers
       ((note-head-interface eng grob fonte) (set! cabecas (cons grob cabecas)))
       ((grob-interface eng grob fonte)
        (if (memq (grob::name grob) captura-simbolos)
            (let* ((fc (ly:translator-context fonte))
                   (mom (ly:context-current-moment ctx))
                   (st (and fc (ly:context-find fc 'Staff))) (vc (and fc (ly:context-find fc 'Voice))))
              ;; Sinal de nota sai na linha `articulacao`; aqui, só o escrito fora de uma `Voice`.
              (if (not (and vc (hashq-ref captura-vozes vc #f) (eq? (grob::name grob) 'Script)))
                  (set! simbolos
                        (cons (list (grob::name grob) grob (ly:moment-main mom) (ly:moment-grace mom)
                                    (if st (hashq-ref captura-pautas st 0) 0)
                                    (if vc (hashq-ref captura-vozes vc 0) 0))
                              simbolos)))))))
      ((initialize eng)
       (set! captura-n-voz 0)
       (set! captura-n-pauta 0)
       (set! captura-pautas (make-hash-table))
       (set! captura-vistos (make-hash-table))
       (set! captura-n-nota 0)
       (set! captura-notas (make-hash-table))
       (set! captura-vozes (make-hash-table))
       (set! captura-pauta-do-tempo #f)
       (emitir `((tipo . "partitura") (p . ,p)
                 (so_midi . ,(eq? #t (ly:context-property ctx 'capturaSoMidi #f))))))
      (listeners
       ((volta-span-event eng ev)
        (emitir (append `((tipo . "volta") (p . ,p))
                        (campos-tempo (captura-contexto-do-tempo ctx))
                        `((dir . ,(if (= (ly:event-property ev 'span-direction) -1)
                                      "inicio" "fim"))
                          (numeros . ,(let ((n (ly:event-property ev 'volta-numbers '())))
                                        (if (list? n) n '())))))))
       ((volta-repeat-start-event eng ev)
        (emitir (append `((tipo . "rep-inicio") (p . ,p))
                        (campos-tempo (captura-contexto-do-tempo ctx))
                        `((vezes . ,(ly:event-property ev 'repeat-count 2))))))
       ;; Saltos (D.C., D.S., Fine, Coda) não viram MusicXML por enquanto: só aviso.
       ((segno-mark-event eng ev) (captura-aviso ctx "segno ignorado"))
       ((coda-mark-event eng ev) (captura-aviso ctx "coda ignorada"))
       ((dal-segno-event eng ev) (captura-aviso ctx "D.S./D.C. ignorado"))
       ((fine-event eng ev) (captura-aviso ctx "fine ignorado"))
       ((volta-repeat-end-event eng ev)
        (emitir (append `((tipo . "rep-fim") (p . ,p))
                        (campos-tempo (captura-contexto-do-tempo ctx))
                        `((volta . ,(ly:event-property ev 'return-count 1)))))))
      ((process-music eng)
       (let ((meta (ly:context-property ctx 'capturaMetadados '())))
         (if (and (pair? meta) (not metadados-emitidos))
             (begin
               (set! metadados-emitidos #t)
               (emitir `((tipo . "metadados") (p . ,p)
                         (campos . ,(objeto (map (lambda (par) (cons (string->symbol (car par)) (cdr par)))
                                                 meta))))))))
       (let* ((c (ly:context-property (captura-contexto-do-tempo ctx) 'currentBarNumber 1))
             (pos-obj (ly:context-property (captura-contexto-do-tempo ctx) 'measurePosition (ly:make-moment 0)))
             (pos (if (ly:moment? pos-obj) (ly:moment-main pos-obj) pos-obj))
             (formula (ly:context-property (captura-contexto-do-tempo ctx) 'timeSignature))
             (barra (ly:context-property (captura-contexto-do-tempo ctx) 'whichBar))
             (cmds (ly:context-property (captura-contexto-do-tempo ctx) 'repeatCommands '())))
         ;; Compasso novo: no primeiro passo, quando `currentBarNumber` muda e
         ;; quando `measurePosition` não avança (volta a 0 ou cai, como no
         ;; `\partial`). Só o número não basta: depois de uma anacruse ele
         ;; continua 1 no primeiro compasso cheio.
         (if (or (not (equal? c compasso-ant))
                 (and pos-ant (< pos pos-ant))
                 (and pos-ant (< pos-ant 0) (>= pos 0)))
             (let* ((ml (ly:context-property (captura-contexto-do-tempo ctx) 'measureLength 1))
                    ;; Na 2.26 é racional; em versões antigas era Moment.
                    (tam (if (ly:moment? ml) (ly:moment-main ml) ml)))
               (emitir (append `((tipo . "compasso") (p . ,p))
                               (campos-tempo (captura-contexto-do-tempo ctx))
                               `((tam . ,(fracao tam))
                                 (medindo . ,(if (ly:context-property (captura-contexto-do-tempo ctx) 'timing #t) #t #f)))))))
         (set! compasso-ant c)
         (set! pos-ant pos)
         ;; Na polimetria, uma fórmula que não dá o compasso (18/16 contra 3/4) não troca a que
         ;; já vale.
         (if (and (pair? formula) (not (equal? formula formula-ant))
                  (or (not formula-ant)
                      (captura-conta-tempo? ctx)
                      (captura-formula-diz-o-compasso? (captura-contexto-do-tempo ctx))))
             (begin
               (set! formula-ant formula)
               (emitir (append `((tipo . "formula") (p . ,p))
                               (campos-tempo (captura-contexto-do-tempo ctx))
                               `((num . ,(car formula)) (den . ,(cdr formula)))))))
         ;; `\bar ""` (barra invisível) é string vazia: não vale.
         (if (and (string? barra) (not (string-null? barra)))
             (emitir (append `((tipo . "barra") (p . ,p))
                             (campos-tempo (captura-contexto-do-tempo ctx))
                             `((glifo . ,barra)))))
         (if (and (pair? cmds) (list? cmds))
             (emitir (append `((tipo . "repeticao") (p . ,p))
                             (campos-tempo (captura-contexto-do-tempo ctx))
                             `((cmds . ,(map captura-comando-repeticao cmds))))))))
      ((finalize eng)
       (let ((feixes (make-hash-table)))
         (for-each (lambda (g) (if (captura-vivo? g) (emitir-cabeca p g feixes))) (reverse cabecas)))
       (for-each (lambda (s)
                   (cond ((captura-vivo? (cadr s)) (emitir-simbolo p s))
                         ;; Pausas iguais em duas vozes: o LilyPond desenha uma e apaga as outras.
                         ((eq? (car s) 'Rest) (emitir-pausa-escondida p s))))
                 (reverse simbolos))
       (emitir `((tipo . "fim") (p . ,p)
                 (t . ,(fracao (ly:moment-main (ly:context-current-moment ctx))))))))))

% Propriedade de contexto que marca o \score que só tinha \midi (passo 05).
% Sem isto o LilyPond recusa `capturaSoMidi = ##t` num \context.
#(for-each
  (lambda (s)
    (set-object-property! s 'translation-type? boolean?)
    (set-object-property! s 'translation-doc "ly2mxml: marcado pela captura"))
  '(capturaSoMidi))
% Passo 18: os campos do \header (do arquivo e do \score) chegam ao engraver de Score por esta
% propriedade, atribuída no começo da música do \score (ver captura-reconstruir).
#(set-object-property! 'capturaMetadados 'translation-type? list?)
#(set-object-property! 'capturaMetadados 'translation-doc "ly2mxml: campos do \\header")

% Passo 05: cada \score ganha as definições de saída que faltam, para que os
% engravers rodem (precisam de um \layout) e para que toda partitura capturada
% gere um MIDI (o passo 06 compara os dois). Com LY2MXML_SEM_MIDI=1 o \midi
% não é acrescentado (o ly2mxml.py usa isso quando não vai comparar).
#(define captura-sem-midi
   (let ((v (getenv "LY2MXML_SEM_MIDI")))
     (and v (not (string-null? v)))))

% Correção 19: quando uma apojatura de uma voz cai sobre notas curtas de outra, o MIDI do
% LilyPond "volta no tempo" e atrasa tudo dali em diante. Com LY2MXML_SEM_APOJATURAS=1 as
% apojaturas saem da música, para gerar um gabarito das notas principais sem esse defeito.
#(define captura-sem-apojaturas
   (equal? (getenv "LY2MXML_SEM_APOJATURAS") "1"))
#(define (captura-tirar-apojaturas musica)
   (music-filter (lambda (m) (not (eq? (ly:music-property m 'name) 'GraceMusic)))
                 (ly:music-deep-copy musica)))

#(define (captura-tipo od)
   (module-ref (ly:output-def-scope od) 'output-def-kind #f))

% Passo 14: `\repeat percent` perde a segunda vez na captura; o `\unfoldRepeats percent`
% resolve. Só mexe no \score que tem percent, e reconstrói mantendo cabeçalho e saídas.
#(define (captura-tem-percent? music)
   (let ((achou #f))
     (music-map (lambda (m)
                  (if (eq? 'PercentRepeatedMusic (ly:music-property m 'name))
                      (set! achou #t))
                  m)
                music)
     achou))

% Campos do \header do arquivo e do \score como alist (string . string); o do \score vale mais.
#(define (captura-metadados score)
   (let* ((module->alist (lambda (h) (if (module? h) (ly:module->alist h) '())))
          (todos (append (module->alist (ly:score-header score))
                         (module->alist (ly:parser-lookup '$defaultheader))))
          (vistos '()))
     (filter-map
      (lambda (par)
        (let ((chave (symbol->string (car par))))
          (if (member chave vistos)
              #f
              (begin
                (set! vistos (cons chave vistos))
                (let ((valor (cdr par)))
                  (if (or (string? valor) (markup? valor) (symbol? valor))
                      (cons chave (captura-texto valor))
                      #f))))))
      todos)))

% Reconstrói o \score quando preciso: desdobra `\repeat percent` e põe os metadados na música.
% Mantém o cabeçalho e as saídas.
#(define (captura-reconstruir score)
   (let* ((musica (ly:score-music score))
          (percent (captura-tem-percent? musica))
          (meta (captura-metadados score)))
     (if (or percent (pair? meta) captura-sem-apojaturas)
         (let* ((base (if captura-sem-apojaturas (captura-tirar-apojaturas musica) musica))
                (m1 (if percent #{ \unfoldRepeats percent #base #} base))
                (m2 (if (pair? meta) #{ \set Score.capturaMetadados = #meta #m1 #} m1))
                (novo (ly:make-score m2)))
           (if (module? (ly:score-header score))
               (ly:score-set-header! novo (ly:score-header score)))
           (for-each (lambda (od) (ly:score-add-output-def! novo od))
                     (ly:score-output-defs score))
           novo)
         score)))

#(define (captura-preparar score0)
   (let* ((score (captura-reconstruir score0))
          (ods (ly:score-output-defs score))
          (tem-layout (any (lambda (od) (eq? (captura-tipo od) 'layout)) ods))
          (tem-midi (any (lambda (od) (eq? (captura-tipo od) 'midi)) ods)))
     ;; Só \midi: layout marcado, para o leitor poder descartar a partitura.
     (if (and (pair? ods) (not tem-layout))
         (ly:score-add-output-def!
          score #{ \layout { \context { \Score capturaSoMidi = ##t } } #}))
     ;; Nenhuma definição: o LilyPond desenharia com o layout padrão, mas só
     ;; enquanto a lista está vazia; então o \layout entra junto com o \midi.
     (if (null? ods)
         (ly:score-add-output-def! score #{ \layout { } #}))
     (if (and (not tem-midi) (not captura-sem-midi))
         (ly:score-add-output-def! score #{ \midi { } #}))
     score))

#(set! toplevel-score-handler
   (let ((h toplevel-score-handler)) (lambda (score) (h (captura-preparar score)))))
#(set! book-score-handler
   (let ((h book-score-handler)) (lambda (b score) (h b (captura-preparar score)))))
#(set! bookpart-score-handler
   (let ((h bookpart-score-handler)) (lambda (b score) (h b (captura-preparar score)))))

\layout {
  \context { \Score \consists #captura-score }
  \context { \Staff \consists #captura-pauta }
  \context { \Voice \consists #captura-voz }
}

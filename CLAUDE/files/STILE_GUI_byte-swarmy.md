# Byte SwarmY: guida di stile della GUI

Istruzioni per l’agente che modifica il Control Center. Il riferimento visivo è `byte-swarmy-completa.svg`, il logo è `byte-swarmy-logo.svg`.

## Regole di lavoro
1. Cambia solo aspetto e disposizione. **Riusa widget, segnali e slot esistenti**: i pulsanti che funzionano devono continuare a funzionare.
2. Controlla prima la versione di PyQt e la struttura della cartella `gui`.
3. Un passo alla volta, con test dopo ogni passo e un commit separato.
4. I dati nell’SVG (rubrica, diff, grafici, documenti di esempio) sono **finti**: non inserirli nel codice.
5. Se una funzione disegnata non esiste, non simularla: elencala e chiedi.

## Colori (tema chiaro)
| Nome | Valore | Uso |
|---|---|---|
| sfondo | `#ffffff` | finestra, intestazione |
| superficie | `#f7f8fa` | pannelli, tile |
| testo | `#1f3354` | testo, pulsanti principali |
| testo secondario | `#6b7280` | descrizioni |
| oro chiaro | `#ecd49a` | elemento attivo |
| crema | `#f7f0dc` | evidenze leggere |
| oro | `#d9b45b` | logo, grafico spider |
| errore | `#c4564c` | errori, temperatura alta |
| successo | `#2f7d46` | esiti positivi |

Colori per azione: aggiungi `#e0f2e4`, cartella `#fbefc4`, aggiorna `#e0ecfd`, elimina `#fde0e0`, seleziona `#ece3fb`, svuota `#fde8d7`.

Temi alternativi selezionabili: “Chiaro ghiaccio” (`#e0ecfd`, `#5b9bff`) e “Chiaro menta” (`#e0f2e4`, `#4fb37a`).

## Testo e forme
- Font Ubuntu o Noto Sans. **Niente corsivo**. Grassetto solo per titoli ed elemento attivo.
- Titolo pagina 24 px, sezione 17 px, testo 14-15 px, note 12-13 px.
- Angoli: tile 18-24 px, pannelli 12-20 px, pulsanti a pillola.
- Parole semplici, comprensibili a chi non conosce l’AI.

## Struttura della finestra
- **Intestazione** bianca e sottile: logo esagonale (apre il menu), linguette dei progetti basse con ✕ (chiude la scheda, con conferma se c’è un lavoro in corso), `+`.
- **In alto a destra:** monitor CPU/GPU, poi un solo pulsante tondo play/pausa all’estremità.
- **Sinistra:** “Archivio progetto” (nuovo file, nuova cartella, aggiorna, elimina) e “Lavori e compiti” (seleziona tutto, aggiorna, nuovo, elimina, svuota coda). Solo icone, con tooltip.
- **Centro:** pagina attiva.
- **In basso:** barra “Cosa deve fare lo sciame?”, 🎙️ e 📎 minimali, “Invia”.
- **Barra di stato:** “Pronto” a sinistra; a destra selettore del motore AI, 💾 (salvataggio automatico, nessun pulsante “Salva”), zoom `− 120% + ↻`.

## Pagine
- **Lavoro:** richiesta, diff dei file, esito dei test, Correggi / Annulla / Accetta. Accetta è disattivato se un test fallisce.
- **Plancia:** ricerca a destra del titolo, griglia di tile con icona, nome e una riga di spiegazione.
- **Documenti RAG:** ricerca, area per trascinare i file, filtri, elenco e anteprima.
- **Circuiti:** JSON, anteprima, risultato del solver, Genera / Risolvi.
- **Miglioramenti:** verdetto, grafico spider a sei assi, otto riquadri numerici. Valori letti dai report reali.
- **Impostazioni:** ricerca a destra del titolo. Schede **Aspetto, Sistema, Avanzate su una riga**, che escono da dietro Archivio, con tagli obliqui stile videogioco ed estremità destra tonda. Le voci di Sistema e Avanzate nell’SVG sono proposte: verifica con quelle reali.

## Comportamenti
- Testo dei pulsanti scelto nelle impostazioni: sotto, a destra, a sinistra, solo icone (predefinito), solo testo (`Qt.ToolButtonStyle`; per il testo a sinistra usa la direzione da destra a sinistra sul solo pulsante).
- Monitor piccolo nell’intestazione, grande con ⤢. Grafici in tempo reale (circa 1 aggiornamento al secondo), numeri sempre visibili, rosso sopra la soglia (60 °C).
- Tile: leggero ingrandimento al passaggio e riduzione al clic, 120 ms circa (`QPropertyAnimation`).
- La ricerca va sotto il titolo solo se la finestra è stretta. Nessun contenuto tagliato allo zoom 120%.
- Motori AI: Ollama, Strata, llama.cpp, ik_llama.cpp, vLLM, LM Studio, KoboldCpp, ExLlamaV3, ciascuno con la sua icona. Mostra come attivi solo quelli installati e compatibili, gli altri disattivati con il motivo.

## Base QSS
```css
QWidget { background:#ffffff; color:#1f3354; font-family:"Ubuntu","Noto Sans"; font-style:normal; font-weight:400; }
QFrame[role="panel"] { background:#f7f8fa; border-radius:14px; }
QPushButton, QToolButton { background:#f7f8fa; border:none; border-radius:18px; padding:8px 14px; }
QPushButton:hover, QToolButton:hover { background:#f7f0dc; }
QPushButton[role="primary"] { background:#1f3354; color:#ffffff; font-weight:700; }
QPushButton:disabled { background:#eef0f4; color:#8a939d; }
QLineEdit { border:1px solid #1f3354; border-radius:18px; padding:8px 16px; }
```
Le linguette oblique e il grafico spider vanno disegnati con `QPainter`.

## Ordine consigliato
1. QSS (colori e niente corsivo). 2. Intestazione, barra di stato e colonna sinistra. 3. Plancia. 4. Impostazioni. 5. Lavoro e Documenti RAG. 6. Monitor e spider.

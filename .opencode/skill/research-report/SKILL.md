---
name: research-report
description: Ricerca online + scrittura di report (PDF / Excel / Word / ODT via LibreOffice) + disegno di grafici e diagrammi SVG. Usa quando l'utente chiede ricerche, confronti, analisi con fonti esterne, report o deliverable scritti, oppure quando serve generare diagrammi/schemi in SVG.
---

# Research Report (ricerca → report → SVG)

## Flusso
1. **Input**: tema/tipo report.
2. **Ricerca online**: `websearch`/`webfetch`/browser; salva URL, titolo, data. Cita fonti; separa fatti da ipotesi; segnala incertezza se fonte debole/assente.
3. **Sintesi**: punti chiave, gap, rischi.
4. **Report**: struttura chiara (scopo, metodo/fonti, risultati, limiti, conclusioni).
5. **SVG/diagrammi**: quando utile (flussi, architetture, confronti).

## Output
- **Testo/MD**: sempre pulito e citato.
- **PDF/ODT/DOCX**: genera sorgente (md/html) poi converti via LibreOffice quando disponibile; riporta comando/output.
- **Excel/CSV**: per dati tabellari; preferisci CSV se sufficiente.
- **SVG**: valido e apribile (Inkscape/Krita/browser); testi leggibili, viewBox coerente.

## Regole
- Niente claim senza fonte o evidenza.
- Date/valute/unità esplicite.
- Non inventare numeri/citazioni; se manca dato, scrivi "non verificato".
- Mantieni deliverable riproducibile (script/comandi usati).

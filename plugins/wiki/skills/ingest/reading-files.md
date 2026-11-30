# Reading source files

Core rules for reading a file that a source fetched (into `~/.cache/wiki-sources/<wiki>/<key>/`) or that sits in `raw/`. They apply to every source type.

- **Text PDFs:** `pdftotext -layout "<file>" -` (or the Read tool).
- **DOCX, XLSX, RTF, ODT, ODS:** LibreOffice headless conversion into the session's scratchpad, e.g. `libreoffice --headless --convert-to txt "<file>" --outdir <scratchpad>` (`csv` for spreadsheets), as described in the wiki's CLAUDE.md.
- **PDFs with no text layer** (scans, drawings): on Linux run
  `{wiki} ocr '<pdf>' <languages>` for a file below the wiki (`raw/...`), or `{wiki} ocr --key=<key> '<pdf>' <languages>` for a fetched file, its path below the cache folder `~/.cache/wiki-sources/<wiki>/<key>/` (relative, not absolute),
  where `<languages>` are the Tesseract codes of the document's languages joined by `+` (e.g. `dan+eng` for Danish documents with English terms; default `eng`), from the wiki's CLAUDE.md "Formats". It writes `raw/ocr/<name>.txt`; then read that text. If `{wiki} ocr` reports that ocrmypdf is missing (Windows), read the PDF's pages as images with the Read tool (`pages` parameter, at most 20 per call).
- **Images:** the Read tool.
- **draw.io (`.drawio`):** XML; read it as text first, since labels and dimensions are often enough. To see the drawing, render it to PNG and read the PNG. A snap install of `drawio` can only read and write under `~/snap/drawio/common/`, so copy the file there, render with `drawio -x -f png -o ~/snap/drawio/common/<name>.png ~/snap/drawio/common/<name>.drawio`, read the PNG, then delete both copies. Never put renders in the repo.
- **Base64 downloads** (a source that returns file content as base64, e.g. Google Drive): `{wiki} decode-download <key> '<input file>' '<path below the folder>'` writes the decoded file into the cache. The input is a file you wrote the base64 into (a path below the wiki, or below the key's cache folder; relative, tried in that order), or the file Claude Code saved a too-large tool result to. A download Claude Code saved as the raw file itself (a `tool-results/*.bin` file): add `--raw` before `<key>`, which copies it unchanged.
- **Formats a source can't export** (its contract's Caveats say which): skip them and list them for the user.

Never copy fetched files into the repo; only `raw/ocr/` text is committed.

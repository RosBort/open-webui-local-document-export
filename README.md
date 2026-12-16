# Open WebUI Local Document Export

A small, self-hosted Open WebUI tool for creating downloadable documents without granting a shell or running model-generated code. It uses Open WebUI's file storage and does not require a separate file server. It is independent of the model provider: Strata is not required.

> **Early release:** This version has been tested with a synthetic PDF in Open WebUI 0.14.0, using a local dependency-path adjustment. A closely related version was also tested with the other formats. The installation instructions, multi-user isolation, LibreOffice rendering and restart behavior still need independent testing. Do not use it for sensitive or multi-user workloads until you have verified your own deployment.

## Formats and limits

| Format | Output |
| --- | --- |
| TXT | UTF-8 text exactly as supplied |
| CSV | UTF-8 text; potentially unsafe spreadsheet-formula prefixes are rejected |
| HTML | A simple document with escaped plain text, not an arbitrary web page |
| PDF | A basic text document |
| ODT | A Writer document |
| ODS | A Calc spreadsheet; separate cells with tabs |
| ODP | An Impress presentation; separate slides with a line containing `---` |

ODS cells are stored as text, not numbers or formulas. Formatting is intentionally basic. The tool limits titles to 300 characters, content to 80,000 characters, tables to 1,000 rows and 64 columns, and presentations to 50 slides. CSV export rejects potential formula prefixes and certain leading control characters at the start of cells using common separators (comma, semicolon, tab and pipe). This conservative check can also reject legitimate values such as negative numbers. It does not cover every spreadsheet or custom import dialect; inspect untrusted CSV and import cells as text. Use ODS for text-only tables.

## Installation

1. Use a self-hosted Open WebUI installation. The integration uses internal Open WebUI Python APIs and may require changes for versions other than 0.14.0.
2. Make the pinned Python dependencies in [`requirements.txt`](requirements.txt) available to the Python environment running Open WebUI. For a Python installation, run `python -m pip install -r requirements.txt` in that environment. For a container, build and test a derived image rather than changing a running container: manual changes inside a container can disappear when it is recreated. Install dependencies from trusted sources; installation itself may require internet access, or use previously verified offline wheels.
3. Ensure the container can read the DejaVu Sans font at `/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf`; PDF creation fails if it is missing.
4. As an Open WebUI administrator, create a tool under **Workspace → Tools** and paste the contents of [`document_export.py`](document_export.py). Keep access **private** until you have tested your access controls.
5. In a new chat, select the tool under **More → Tools**. Ask, for example: “Use Local Document Export to create a PDF named `example.pdf`, with title `Example` and text `Hello world`.” Click the resulting attachment, then its filename to download. Create one file at a time.

The file preview may say “No content” because generated files are stored without document indexing; download the file to inspect it. The tool uses Open WebUI's file upload and user context rather than a separate download service.

For example, the following **untested container-build template** installs the dependencies into an image based on Open WebUI 0.14.0:

```dockerfile
FROM ghcr.io/open-webui/open-webui:v0.14.0
COPY requirements.txt /tmp/document-export-requirements.txt
RUN python -m pip install --no-cache-dir -r /tmp/document-export-requirements.txt
```

Save it as `Dockerfile` next to `requirements.txt`, build it with `docker build -t open-webui-local-export .`, and use the resulting image in your existing deployment. Review image provenance, pin a trusted digest, preserve your data volume and back up your installation before changing it. The build downloads software unless you configure an offline package source.

## Privacy and safety

The tool does not itself send documents to an external API or invoke a shell. This **does not** make an entire Open WebUI deployment private: the selected model, storage backend, browser, network and administrators may still access or transmit content. Configure and verify these components separately.

Open WebUI tools run trusted Python code with the server process's permissions. Only an administrator should install reviewed code. Before using real data, verify file ownership, access by a different signed-in user and by anonymous users, external network restrictions, downloads, backups and behavior after a restart. Treat generated files as untrusted; HTML is escaped, but other formats can still be dangerous when opened in external software.

## Tests

With Python 3.10 or later and the dependencies installed:

```text
python -m unittest discover -s tests -v
```

The tests use synthetic data and mocked Open WebUI objects. They do not replace testing inside your own Open WebUI instance or opening the resulting files in LibreOffice.

## Deutsch

Das Werkzeug erstellt lokal TXT, CSV, HTML, PDF sowie ODT, ODS und ODP über die vorhandene Open-WebUI-Dateiverwaltung. Es öffnet keine Shell und benötigt keinen zusätzlichen Dateiserver. Installation und Datenschutz hängen trotzdem von der eigenen Open-WebUI-, Modell- und Speicherkonfiguration ab. Der Funktionsumfang und die noch offenen Tests stehen oben; vor der Verwendung vertraulicher Daten bitte insbesondere Zugriffsrechte und Netzwerk prüfen.

## License

The project is available under the [MIT License](LICENSE). Dependencies have their own licenses.

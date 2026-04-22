# Curriculum Visualizer

## Setup
```bash
uv sync
```

## Convert CSV/XLSX to JSON
```bash
uv run curriculum-visualizer data/file1.csv data/file2.xlsx
```
JSON files are written to `output/json_files/`.

## Render PDFs from all JSON files
```bash
uv run curriculum-visualizer
```
PDF files are written to `output/pdf_files/` using the same base names, for example `curriculum_name_vi.pdf` and `curriculum_name_en.pdf`.

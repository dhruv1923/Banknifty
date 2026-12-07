"""
Fast page-indexed text extractor using C++ PDFium (pypdfium2) across all archived PDFs,
with Windows WinRT OCR fallback only for scanned-image documents.
Caches extracted text with [PAGE N] markers to data/raw/fundamentals/pdf_text/.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
import subprocess
import tempfile
import warnings

import pypdfium2 as pdfium

warnings.filterwarnings("ignore")

REPO_ROOT = Path(__file__).resolve().parent.parent
PDF_ROOT = REPO_ROOT / "data" / "raw" / "fundamentals" / "pdfs"
TXT_ROOT = REPO_ROOT / "data" / "raw" / "fundamentals" / "pdf_text"
TXT_ROOT.mkdir(parents=True, exist_ok=True)


def ocr_images_winrt(image_paths: list[Path]) -> list[str]:
    if not image_paths:
        return []
    paths_ps = ", ".join(f'"{str(p)}"' for p in image_paths)
    ps = f"""
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Media.Ocr, ContentType=WindowsRuntime]
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {{ $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' }})[0]
Function Await($WinRtTask, $ResultType) {{
    $netTask = $asTaskGeneric.MakeGenericMethod($ResultType).Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    $netTask.Result
}}
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
$files = @({paths_ps})
foreach ($fp in $files) {{
    Write-Output "===OCR_PAGE_START==="
    try {{
        $file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($fp)) ([Windows.Storage.StorageFile])
        $stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
        $decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
        $sbmp = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
        $res = Await ($engine.RecognizeAsync($sbmp)) ([Windows.Media.Ocr.OcrResult])
        Write-Output $res.Text
        $stream.Dispose()
    }} catch {{
        Write-Output ""
    }}
}}
"""
    proc = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=180)
    chunks = proc.stdout.split("===OCR_PAGE_START===")
    out = [c.strip() for c in chunks[1:]]
    while len(out) < len(image_paths):
        out.append("")
    return out[: len(image_paths)]


def extract_one_pdf(pdf_path: Path) -> tuple[str, str]:
    rel = pdf_path.relative_to(PDF_ROOT)
    out_txt = TXT_ROOT / rel.with_suffix(".txt")
    if out_txt.exists() and out_txt.stat().st_size > 20:
        return pdf_path.name, "cached"

    out_txt.parent.mkdir(parents=True, exist_ok=True)
    doc = pdfium.PdfDocument(str(pdf_path))
    n_pages = len(doc)
    # Financial tables & press release highlights appear in first 16 pages of decks/filings
    max_pages = min(n_pages, 16) if n_pages > 20 else n_pages

    page_texts: list[str] = []
    scanned_indices: list[int] = []
    for idx in range(max_pages):
        try:
            tp = doc[idx].get_textpage()
            t = (tp.get_text_range() or "").strip()
            tp.close()
        except Exception:
            t = ""
        page_texts.append(t)
        if len(t) < 40 and idx < 10:
            scanned_indices.append(idx)

    mode = "digital"
    if scanned_indices:
        other_chars = sum(len(page_texts[i]) for i in range(1, max_pages)) if max_pages > 1 else len(page_texts[0])
        if other_chars < 300:
            mode = "ocr"
            try:
                with tempfile.TemporaryDirectory() as td:
                    img_paths: list[Path] = []
                    ocr_page_nums: list[int] = []
                    for idx in scanned_indices[:8]:
                        bmp = doc[idx].render(scale=2.5)
                        ip = Path(td) / f"page_{idx+1}.png"
                        bmp.to_pil().save(ip)
                        img_paths.append(ip)
                        ocr_page_nums.append(idx)
                    ocr_results = ocr_images_winrt(img_paths)
                    for idx, ocr_txt in zip(ocr_page_nums, ocr_results):
                        if ocr_txt:
                            page_texts[idx] = ocr_txt
            except Exception as e:
                mode = f"ocr_err:{e}"
    doc.close()

    parts = [f"[PAGE {idx + 1}]\n{t}" for idx, t in enumerate(page_texts)]
    out_txt.write_text("\n\n".join(parts), encoding="utf-8")
    return pdf_path.name, mode


def main() -> None:
    pdfs = sorted(PDF_ROOT.rglob("*.pdf"))
    pending = [p for p in pdfs if not (TXT_ROOT / p.relative_to(PDF_ROOT).with_suffix(".txt")).exists()]
    print(f"Total PDFs={len(pdfs)}, pending extraction={len(pending)}", flush=True)
    counts = {"digital": 0, "ocr": 0, "cached": 0, "other": 0}
    with ProcessPoolExecutor(max_workers=4) as pool:
        futs = [pool.submit(extract_one_pdf, p) for p in pending]
        for i, f in enumerate(as_completed(futs), 1):
            try:
                _, mode = f.result()
                if mode in counts:
                    counts[mode] += 1
                else:
                    counts["other"] += 1
            except Exception:
                counts["other"] += 1
            if i % 100 == 0 or i == len(futs):
                print(f"Progress: {i}/{len(futs)} -> {counts}", flush=True)


if __name__ == "__main__":
    main()

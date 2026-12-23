"""render.py <pdf> <out prefix> [scale]: one PNG per page, form fields drawn."""
import sys, pypdfium2 as pdfium
pdf = pdfium.PdfDocument(sys.argv[1]); pdf.init_forms()
for i, page in enumerate(pdf):
    page.render(scale=float(sys.argv[3]) if len(sys.argv) > 3 else 2, may_draw_forms=True).to_pil().save(f"{sys.argv[2]}_p{i+1}.png")

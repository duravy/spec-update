"""Aspose.PDF for Python (evaluation mode, no licence): PDF -> DOCX in Flow and Textbox modes."""
import sys, time
import aspose.pdf as ap

src, outdir = sys.argv[1], sys.argv[2]
for mode_name, const in (("Flow","FLOW"), ("Textbox","TEXTBOX"), ("EnhancedFlow","ENHANCED_FLOW")):
    mode = getattr(ap.DocSaveOptions.RecognitionMode, const)
    if mode is None:
        print("no mode", mode_name); continue
    doc = ap.Document(src)
    print("pages in doc:", len(doc.pages))
    opts = ap.DocSaveOptions()
    opts.format = ap.DocSaveOptions.DocFormat.DOC_X
    opts.mode = mode
    try:
        opts.relative_horizontal_proximity = 2.5
    except Exception: pass
    t = time.time()
    doc.save(f"{outdir}/HPB-OPS-SPEC-014_v3.2_{mode_name}.docx", opts)
    print(mode_name, "saved in %.1fs" % (time.time() - t))

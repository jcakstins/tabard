# Certificate: one page, A4 landscape

`certificate`: the logo, the document's title and date (filled from the `Document`), who it is presented to and why, and
lines to sign. Text areas with words of their own (`presented`, `date_label`, `signer_label`) may be left out.

```python
import tabard as tb

cert = tb.Document("Certificate of completion", date="12 December 2026")
cert.page(
    layout="certificate",
    recipient="Ana Berg",
    reason="for completing the harbour pilot course, 120 hours at sea",
    signer="Joe Hale, Chief Pilot",
)
print(cert.save("certificate.pdf") or "no problems")
cert.save("certificate.png")
```

- One page per person: call `page(...)` again in a loop; the title and date are the document's.
- `print(tb.Brand.load().pages["certificate"])` lists every area. `format="us-letter landscape"` for US paper (it scales).

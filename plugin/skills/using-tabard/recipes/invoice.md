# Quote and invoice

`invoice` is built in, A4: the logo and the sender, the recipient where a window envelope shows it, the numbers and dates
beside it, the line items, the terms and the payment details across the foot. The report's title says which it is
("Invoice INV-0231", "Quote Q-1042"). Items past the first page go on pages of a small header of their own.

```python
import tabard as tb

invoice = tb.Report("Invoice INV-0231", layout="invoice")
invoice.place(
    sender="**Fernhill Harbour Office**  \n4 Quay Street  \nBristol BS1 4XX",
    recipient="Ms Hannah Whitlock  \n17 Ashton Vale Road  \nBristol BS3 2HQ",
    reference="Invoice no. INV-0231  \nDate: 4 January 2027  \nDue: 18 January 2027",
    terms="Please pay within 14 days, quoting the invoice number.",
    payment="Quay Bank  \nSort code 00-00-00  \nAccount 00000000",
)
invoice.add(
    tb.table(
        [
            ["Day pass", "1", "12.00", "12.00"],
            ["Monthly membership", "2", "55.00", "110.00"],
            [tb.cell("Total due", strong=True), "", "", tb.cell("122.00", strong=True)],  # the totals row
        ],
        columns=["Item", "Qty", "Unit price (£)", "Amount (£)"],  # money columns are right-aligned
    ),
    "Thank you.",
)
print(invoice.save("invoice.pdf") or "no problems")  # also .png to look at, .docx to edit
```

- Every area but `recipient` is optional.
- A quote is the same layout with another title and `terms="Valid for 30 days."`.

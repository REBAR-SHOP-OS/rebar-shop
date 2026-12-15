# Rebar Send Stamp Gate — design note

**Problem.** On Dec 10, 20 quote sends and 6 invoice sends went out with no human
APPROVED stamp. Odoo's send road had no gate; the rule existed only as words, and the
"stamp" was a word in chatter that any agent could also type.

**Decision: block, not warn.** Every Odoo 17 send road this addon touches can raise a
`UserError` cleanly (before the composer opens, or before the mail is built), so a hard
block is possible everywhere it is wired. A warning would repeat Dec 10: people click past it.
The one exception is the background (cron) invoice queue. Raising there would fail the
whole batch, so unstamped invoices are dropped from the queue, with a note on the
record and a server-log warning.

**The stamp is a field, not a word.** Each quote (`sale.order`) and invoice
(`account.move`) gets *Approved by*, *Approved at* and *Approved amount*.
- Only the **APPROVE to send** button sets these fields. The button checks that the
  clicking user is in **Send Approver (human)**, is not in **Send Agent**, and is not a
  portal user.
- Direct writes to the stamp fields are refused unless running as superuser. A context
  flag would not work here: RPC callers control the context.
- The stamp is bound to the total. If the amount changes, the stamp stops counting and
  the send is blocked again.
- Every stamp and every clear is written to the record's chatter.

**Who can send.** Any human may send a stamped record. A login in **Send Agent** can
never send, even a stamped record ("a send is a human's act only", Sattar, Dec 10).

**Roads closed**
| Road | Hook |
|---|---|
| Quote "Send by Email" / PRO-FORMA | `sale.order.action_quotation_send` (before the composer opens) |
| Quote composer send | `sale.order.message_post` when `mark_so_as_sent` is set |
| Invoice Send & Print with email ticked | `account.move.send.action_send_and_print`, `_process_send_and_print` |
| Invoice batch send (cron) | `_process_send_and_print` with no wizard: drop and log |
| Portal **Share** wizard (customer gets a live link to the quote or invoice by email) | `portal.share.action_send_mail`, checked before `_send_public_link` / `_send_signup_link` run |

Printing or downloading without sending is not gated.

**NO-BID / HOLD override (v2).** Before the stamp is even considered, the gate
reads the CRM lead the document answers to (a quote's own opportunity; an
invoice's, through its origin order). A recorded ruling blocks the send
outright, stamps or not: the lead was set lost (`action_set_lost` leaves it
inactive), or it carries a `NO-BID` / `HOLD` tag. "Recorded" means that data on
the lead — a chatter opinion is not a ruling and does not block. This is the
S05375 class from the T-Q3 spec (point 5), which v1 did not implement.

**Shop drawings.** There is no shop-drawing model or drawing-specific send
road in this repository (searched, Dec 14). Drawings leave Odoo as attachments
on the sale order, through the same roads above — and every one of those roads
is gated, attachment or not. If drawings ever get their own model or send
button, that road must call `_send_stamp_check()` too.

**Roads NOT closed (known limits)**
- A raw `message_post` or `mail.template.send_mail` call over RPC, or any send that
  bypasses the screens above. (The portal Share wizard was on this list in v1;
  v2 closes it.)
- The automatic order-confirmation mail on confirm, and portal signature or payment
  mails.
- An agent working under a human's own login (for example Neel's or Saurabh's) looks
  human to code. This gate cannot tell them apart. Agents need their own logins in
  **Send Agent**.

**Rollout (Sattar only)**
1. Merge, promote, and install the module. Nothing changes until it is installed.
2. On install, every open unstamped quote and invoice is blocked from email until
   someone stamps it.
3. Add the approver humans (for example Ben and Saurabh) to Send Approver.
4. Add every agent or API login to Send Agent.

**Rollback.** Uninstall the module, or revert the merge commit. The stamp fields are
added columns only; no existing data is changed.

**Two stamps (v3, Sattar's ruling Dec 15 2026).** A send now needs BOTH stamps,
from two different people:
1. **QC stamp** — a human in **QC Approver (human)** (Ben's seat) clicks
   **QC APPROVE quantities**. It binds to a fingerprint of the document lines
   (product, quantity, unit price): change any line and the QC stamp stops
   counting.
2. **Send stamp** — a human in **Send Approver (human)** clicks **APPROVE to
   send**. It can only be placed while a valid QC stamp stands, and never by
   the person who placed the QC stamp. It binds to the total, as before.

One stamp alone never releases a send. Clearing the QC stamp clears the send
stamp with it (the sender approved THOSE quantities); clearing the send stamp
leaves the QC stamp standing. Rollout adds one step: put the QC human (Ben)
in **QC Approver (human)**.

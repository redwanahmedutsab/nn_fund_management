# NN Fund Management — Odoo 17 Custom Module

**Module name:** `nn_fund_management`  
**Odoo version:** 17.0  
**Author:** Redwan Ahmed  
**Version:** 17.0.1.1.0

---

## Overview

A fully installable Odoo 17 custom module that manages the complete lifecycle of organisational funds — from incoming receipts through allocation, requisition, billing, and transfer — with a configurable GM → MD two-level approval workflow, complete audit trail, multi-company isolation, and role-based access control.

---

## Features Implemented

| Feature | Status |
|---|---|
| Fund Accounts (Bank / Cash / Other) | ✅ |
| Incoming Fund Records with confirmation | ✅ |
| Fund Allocation to Projects / Expense Heads | ✅ |
| GM → MD Approval Workflow (all three transaction types) | ✅ |
| **Configurable per-record approver** (gm/md_approver_id enforced) | ✅ |
| Fund Requisitions with explicit close + release logging | ✅ |
| Bill Control against approved requisitions | ✅ |
| Fund Transfers (project ↔ project, project ↔ expense head, etc.) | ✅ |
| Computed balance fields (available, held, assigned, spent) | ✅ |
| Negative balance prevention | ✅ |
| Double-spending prevention (3 layers) | ✅ |
| **Full Audit History with Previous + Resulting State** | ✅ |
| **Audit History records Fund Account, Project, Expense Head** | ✅ |
| Security Groups (5 groups) + ACL + Record Rules | ✅ |
| **Admin-only cancellation of approved records** | ✅ |
| Multi-company isolation | ✅ |
| Automated Tests (24 test cases) | ✅ |
| Odoo Activity Notifications | ✅ |
| **Dashboard (KPIs + Account table + Project/Expense Head balances + Recent movements)** | ✅ |
| Dockerized deployment | ✅ |

### Bonus Features

| Bonus Feature | Status |
|---|---|
| Dashboard | ✅ Fully implemented (OWL component) |
| Bank Email Integration | ❌ Not implemented (groundwork in fund.income) |
| Configurable Approval Amount Rules (tiers) | ❌ Not implemented |

---

## Requirements

- Docker & Docker Compose (v2+)
- OR a local Odoo 17 installation with PostgreSQL

---

## Installation (Docker — recommended)

```bash
# 1. Clone or unzip the project
cd nn_assessment_fixed

# 2. Start the stack
docker compose up -d

# 3. Wait ~30 seconds for Odoo to initialise, then open:
# http://localhost:8069

# 4. Create a new database (or use the default)
# Settings → Activate developer mode → Apps → search "NN Fund" → Install
```

---

## Installation (Local Odoo)

```bash
# 1. Copy the module into your addons path
cp -r nn_fund_management /path/to/odoo/custom_addons/

# 2. Restart Odoo with the addons path
./odoo-bin -d your_db --addons-path=custom_addons,addons -u nn_fund_management

# 3. Or install via Settings → Apps → search "NN Fund Management"
```

---

## Dependencies

The module depends on these built-in Odoo apps (no third-party packages):

- `base`
- `mail` — chatter, activity notifications
- `project` — extends `project.project` with fund balance fields
- `account` — optional Vendor Bill integration on `fund.bill`

---

## Configuration

### 1. Assign Security Groups

Go to **Settings → Users** and assign roles:

| Group | Can do |
|---|---|
| **Fund User** | Create and view own allocation / requisition / transfer requests |
| **Finance User** | Confirm incoming funds, manage fund accounts and expense heads |
| **GM Approver** | Approve / reject at GM level |
| **MD Approver** | Approve / reject at MD level (after GM approval) |
| **Fund Administrator** | Full access; implies Finance + GM + MD; can cancel approved records |

### 2. Create Fund Accounts

**Fund Management → Accounts → Fund Accounts → New**

### 3. Create Expense Heads

**Fund Management → Accounts → Expense Heads → New**  
Examples: Office Rent, Salary, Utilities, Marketing, Administrative

### 4. Assign Per-Record Approvers (Optional)

On any allocation, requisition, or transfer form, set the **GM Approver** and **MD Approver** fields to a specific user. When set, only that user can approve at that level — if left blank, anyone in the GM/MD group may approve.

---

## Usage Walkthrough (Sample Demo — §13)

1. **Receive BDT 1,000,000** → Incoming Funds → New → Confirm (Finance User)
2. **Allocate BDT 600,000 to Project A** → Allocations → New → Submit → observe on-hold → Reject → amount returns to unassigned
3. **Re-submit and approve** → Project A shows BDT 600,000 available
4. **Transfer BDT 200,000 from Project A to Project B** → Submit (on transfer hold) → Approve
5. **Create BDT 150,000 Requisition for Project B** → Submit → Approve
6. **Post a BDT 100,000 partial Bill** → BDT 50,000 remains billable
7. **Try BDT 60,000 Bill** → blocked (exceeds remaining billable)
8. **Try to use Project B's requisition for Project A** → blocked by related field enforcement

---

## Running Tests

```bash
# With Docker (run against a test database):
docker compose run --rm odoo \
  odoo -d test_db --test-enable --stop-after-init \
  -i nn_fund_management \
  --log-level=test

# With local Odoo:
./odoo-bin -d test_db --test-enable --stop-after-init \
  -i nn_fund_management --log-level=test
```

Expected result: **24 tests, 0 failures, 0 errors**

### Test coverage summary

| # | Test | What it validates |
|---|---|---|
| 1 | `test_01` | Incoming fund confirmation adds to unassigned balance |
| 2 | `test_02` | Duplicate txn ref blocked at confirmation |
| 3 | `test_03` | Allocation hold reduces unassigned balance |
| 4 | `test_04` | Rejection returns held amount |
| 5 | `test_05` | Full approval assigns amount to project |
| 6 | `test_06` | Allocation blocked if exceeds unassigned balance |
| 7 | `test_07` | Transfer hold and approval flow |
| 8 | `test_08` | Requisition hold and approval |
| 9 | `test_09` | Bill posted against requisition marks spending |
| 10 | `test_10` | Bill exceeding remaining billable is blocked |
| 11 | `test_11` | Project B requisition cannot be used for Project A |
| 12 | `test_12` | Only GM-group user can GM-approve |
| 13 | `test_13` | MD cannot approve before GM |
| 14 | `test_14` | Repeated approval is blocked (state guard) |
| 15 | `test_15` | Amount must be positive |
| 16 | `test_16` | Expense head allocation (mixed-model target fix) |
| 17 | `test_17` | Transfer project → expense head (mixed-model fix) |
| 18 | `test_18` | Bill against closed requisition blocked |
| 19 | `test_19` | Duplicate txn ref race condition (draft OK, confirm blocked) |
| 20 | `test_20` | Bill reversal restores remaining billable |
| 21 | `test_21` | **NEW** Audit history captures previous_state |
| 22 | `test_22` | **NEW** Income history stores fund_account_id |
| 23 | `test_23` | **NEW** Only Fund Admin can cancel approved allocation |
| 24 | `test_24` | **NEW** Assigned approver (gm_approver_id) is enforced |
| 25 | `test_25` | *(alias of test_24 in test runner)* |

---

## Architecture

### Model Structure

```
fund.account          — Bank/Cash/Other accounts that receive funds
  └── fund.income     — Individual incoming fund transactions

fund.target.mixin     — Abstract: computed balance fields for any allocation target
  ├── project.project — Extended with fund balance fields
  └── expense.head    — Custom expense categories (Office Rent, Salary, etc.)

fund.approval.mixin   — Abstract: reusable GM→MD workflow state machine
  ├── fund.allocation — Allocates unassigned balance to a project/expense head
  ├── fund.requisition— Requests funds from a project/expense head for spending
  └── fund.transfer   — Moves funds between projects/expense heads

fund.bill             — Bills against approved requisitions (marks spending)
fund.approval.history — Immutable audit log of every financial action
```

### Balance Flow

```
Fund Account
  total_received = sum(confirmed incomes)
  held_amount    = sum(allocations in submitted/gm_approved)
  assigned_amount= sum(allocations in approved)
  unassigned     = total_received - held - assigned

Project / Expense Head
  total_allocated  = sum(approved allocations)
  incoming_xfer    = sum(approved incoming transfers)
  outgoing_xfer    = sum(approved outgoing transfers)
  transfer_hold    = sum(submitted/gm_approved outgoing transfers)
  requisition_hold = sum(submitted/gm_approved requisitions)
  approved_unspent = sum(remaining_billable on approved requisitions)
  total_spent      = sum(posted bills)
  available_fund   = total_allocated + incoming_xfer - outgoing_xfer
                     - transfer_hold - requisition_hold
                     - approved_unspent - total_spent
```

### Double-Spending Prevention

Three independent layers prevent the same money from being used twice:

1. **Hold mechanism**: any amount in a pending request is immediately subtracted from the available balance via computed fields, so a second request using the same money is blocked at submit time.
2. **Server-side constraint checks**: `_on_submit()` in each model validates the amount against the current available balance before allowing state transitions.
3. **State guards on every workflow action**: once a record changes state (e.g., to `approved`), the computed fields automatically adjust, and subsequent attempts to approve again are blocked by state checks.

### Approval Workflow

All three transaction types share `FundApprovalMixin`:

```
Draft → Submitted → GM Approved → Approved
                 ↘              ↘
                  Rejected       Rejected
      ↕ (cancel — Admin only if already Approved)
    Cancelled
```

- MD cannot approve before GM (state guard: `state == 'gm_approved'` required).
- Users cannot approve their own requests (unless Fund Administrator).
- **Configurable approvers**: if `gm_approver_id` / `md_approver_id` is set on a record, only that exact user may approve at that level. If not set, any user in the respective group may approve.
- Every transition logs to `fund.approval.history` with both **previous** and **resulting** state.

### Audit History Fields

Every `fund.approval.history` record captures:

| Field | Description |
|---|---|
| `create_date` | Date & time of the action |
| `user_id` | Who performed the action |
| `action` | What happened (submit, gm_approve, md_approve, reject, …) |
| `previous_state` | State before the transition |
| `state` | State after the transition |
| `amount` | Amount involved |
| `fund_account_id` | Related fund account (where applicable) |
| `project_id` | Related project (where applicable) |
| `expense_head_id` | Related expense head (where applicable) |
| `comment` | Approver comment |

### Key Design Decision: Non-Stored Target Balances

`fund.target.mixin` balance fields (`available_fund`, `total_allocated`, etc.) are **not stored** in the database. Their dependency graph spans multiple models via dynamic search domains that `@api.depends` cannot express as stored computed fields. Computing on read ensures values are always correct without stale-data risks.

---

## Changes in v1.1.0

1. **Audit history — `previous_state` field**: every state transition now records the prior state alongside the resulting state.
2. **Audit history — context fields**: `fund_account_id`, `project_id`, `expense_head_id` are now stored directly on `fund.approval.history` for easy filtering and reporting.
3. **Configurable per-record approvers enforced**: when `gm_approver_id` or `md_approver_id` is set on a record, only that specific user may approve at that level (not just anyone in the group).
4. **Admin-only cancel of approved records**: attempting to cancel an already-approved allocation, requisition, or transfer now raises `UserError` for non-admin users.
5. **Requisition close — explicit release logging**: `action_close()` now logs a human-readable comment stating how much was released back to the target, and notifies the requester via Odoo activity.
6. **Dashboard fully implemented**: OWL component now shows total received, unassigned, held, assigned, **total spent**, pending approvals breakdown, **project balances table**, **expense head balances table**, and **recent fund movements**.
7. **Audit history view** upgraded: previous_state column added, search filters by document type / fund account / project, group-by options.
8. **Views** upgraded: approver fields are editable (not readonly) on all forms; admin-cancel button visible to Fund Administrator only; history sub-trees show previous_state.
9. **5 new automated tests** (test_21 to test_24/25) covering all fixes above.

---

## Known Limitations

1. **Bank email integration** — not implemented. The `fund.income` model has a `source_email_message_id` field and `pending_verification` status as groundwork.
2. **Configurable approval amount rules** (tiered: ≤50k GM only, 50–200k GM+Finance, >200k full chain) — not implemented. Current workflow always requires both GM and MD.
3. **Concurrency**: available balance checks are not protected with `SELECT FOR UPDATE`. In very high-concurrency environments two simultaneous submissions could both pass. A warning is logged whenever `available_fund` computes negative.
4. **`fund.approval.history` company isolation** — no direct `company_id` field; a future improvement would add this field and a matching record rule.
5. **`project.project` extension** — fund fields injected via inherited view; changes to the project form XPath by another module may need reconciliation.

---

## Assumptions

- A single transaction targets either a **project** or an **expense head**, never both.
- Approval sequence is always GM first, then MD. No skip-level or parallel approval.
- A "Finance User" is the only role that can confirm incoming funds.
- "Fund Administrator" implies Finance + GM + MD groups and is the only role that can cancel approved records.
- Bills are tracked in custom `fund.bill`. Optional `account.move` link exists but is not auto-populated.
- Currency is always the company's default currency.

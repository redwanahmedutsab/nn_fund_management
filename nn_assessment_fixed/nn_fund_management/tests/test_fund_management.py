# -*- coding: utf-8 -*-
from odoo.tests.common import TransactionCase, tagged
from odoo.exceptions import ValidationError, UserError
from odoo.tests import Form


@tagged('post_install', '-at_install')
class TestFundManagement(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Users = cls.env['res.users']

        # Groups
        grp_fund_user = cls.env.ref('nn_fund_management.group_fund_user')
        grp_finance = cls.env.ref('nn_fund_management.group_fund_finance_user')
        grp_gm = cls.env.ref('nn_fund_management.group_fund_gm_approver')
        grp_md = cls.env.ref('nn_fund_management.group_fund_md_approver')

        # Users
        cls.requester = Users.create({
            'name': 'Requester User',
            'login': 'requester@test.com',
            'email': 'requester@test.com',
            'groups_id': [(6, 0, [
                cls.env.ref('base.group_user').id,
                grp_fund_user.id,
                grp_finance.id,
            ])],
        })
        cls.gm_user = Users.create({
            'name': 'GM Approver',
            'login': 'gm@test.com',
            'email': 'gm@test.com',
            'groups_id': [(6, 0, [
                cls.env.ref('base.group_user').id,
                grp_gm.id,
            ])],
        })
        cls.md_user = Users.create({
            'name': 'MD Approver',
            'login': 'md@test.com',
            'email': 'md@test.com',
            'groups_id': [(6, 0, [
                cls.env.ref('base.group_user').id,
                grp_md.id,
            ])],
        })

        # Master data
        cls.fund_account = cls.env['fund.account'].create({
            'name': 'Test Bank Account',
            'account_type': 'bank',
        })
        cls.project_a = cls.env['project.project'].create({'name': 'Project A'})
        cls.project_b = cls.env['project.project'].create({'name': 'Project B'})
        cls.expense_head = cls.env['expense.head'].create({'name': 'Office Rent'})

    # ------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------
    def _confirm_income(self, amount, ref):
        income = self.env['fund.income'].with_user(self.requester).create({
            'fund_account_id': self.fund_account.id,
            'amount': amount,
            'transaction_reference': ref,
        })
        income.with_user(self.requester).action_confirm()
        return income

    def _full_approve(self, record):
        record.action_submit()
        record.with_user(self.gm_user).action_gm_approve()
        record.with_user(self.md_user).action_md_approve()
        return record

    # ------------------------------------------------------------
    # 1. Incoming funds
    # ------------------------------------------------------------
    def test_01_income_confirmation_updates_unassigned_balance(self):
        self._confirm_income(1_000_000, 'TXN001')
        self.assertEqual(self.fund_account.unassigned_balance, 1_000_000)
        self.assertEqual(self.fund_account.total_received, 1_000_000)

    def test_02_duplicate_transaction_reference_blocked(self):
        self._confirm_income(100_000, 'DUPREF')
        with self.assertRaises(ValidationError):
            self._confirm_income(50_000, 'DUPREF')

    # ------------------------------------------------------------
    # 2. Allocation: submit -> hold -> reject -> resubmit -> approve
    #    (Sample demonstration steps 1-5)
    # FIX VERIFIED: _get_fund_targets no longer raises TypeError
    # ------------------------------------------------------------
    def test_03_allocation_full_lifecycle_with_reject_and_resubmit(self):
        self._confirm_income(1_000_000, 'TXN-ALLOC')

        allocation = self.env['fund.allocation'].with_user(self.requester).create({
            'fund_account_id': self.fund_account.id,
            'project_id': self.project_a.id,
            'amount': 600_000,
        })

        # Submit -> amount goes on hold
        allocation.action_submit()
        self.assertEqual(allocation.state, 'submitted')
        self.assertEqual(self.fund_account.held_amount, 600_000)
        self.assertEqual(self.fund_account.unassigned_balance, 400_000)

        # GM approve
        allocation.with_user(self.gm_user).action_gm_approve()
        self.assertEqual(allocation.state, 'gm_approved')

        # Reject after GM approval -> money returns to unassigned
        allocation.with_user(self.md_user).action_reject()
        self.assertEqual(allocation.state, 'rejected')
        self.assertEqual(self.fund_account.unassigned_balance, 1_000_000)
        self.assertEqual(self.fund_account.held_amount, 0)

        # Reset to draft and resubmit
        allocation.action_reset_draft()
        self.assertEqual(allocation.state, 'draft')
        allocation.action_submit()
        self.assertEqual(self.fund_account.unassigned_balance, 400_000)

        # Approve fully this time
        allocation.with_user(self.gm_user).action_gm_approve()
        allocation.with_user(self.md_user).action_md_approve()
        self.assertEqual(allocation.state, 'approved')

        # Now available under Project A, fund account no longer holds it
        self.assertEqual(self.fund_account.held_amount, 0)
        self.assertEqual(self.fund_account.assigned_amount, 600_000)
        self.assertEqual(self.fund_account.unassigned_balance, 400_000)
        self.assertEqual(self.project_a.total_allocated, 600_000)
        self.assertEqual(self.project_a.available_fund, 600_000)

    def test_04_allocation_blocked_if_exceeds_unassigned_balance(self):
        self._confirm_income(100_000, 'TXN-SMALL')
        allocation = self.env['fund.allocation'].create({
            'fund_account_id': self.fund_account.id,
            'project_id': self.project_a.id,
            'amount': 200_000,
        })
        with self.assertRaises(ValidationError):
            allocation.action_submit()

    def test_05_allocation_requires_exactly_one_target(self):
        self._confirm_income(100_000, 'TXN-TARGET')
        with self.assertRaises(ValidationError):
            self.env['fund.allocation'].create({
                'fund_account_id': self.fund_account.id,
                'project_id': self.project_a.id,
                'expense_head_id': self.expense_head.id,
                'amount': 50_000,
            })
        with self.assertRaises(ValidationError):
            self.env['fund.allocation'].create({
                'fund_account_id': self.fund_account.id,
                'amount': 50_000,
            })

    # ------------------------------------------------------------
    # 3. Transfer (Sample demonstration steps 6-8)
    # FIX VERIFIED: _get_fund_targets now handles mixed model types safely
    # ------------------------------------------------------------
    def test_06_transfer_between_projects(self):
        self._confirm_income(1_000_000, 'TXN-TRANSFER')

        allocation = self.env['fund.allocation'].create({
            'fund_account_id': self.fund_account.id,
            'project_id': self.project_a.id,
            'amount': 600_000,
        })
        self._full_approve(allocation)
        self.assertEqual(self.project_a.available_fund, 600_000)

        transfer = self.env['fund.transfer'].create({
            'source_project_id': self.project_a.id,
            'destination_project_id': self.project_b.id,
            'amount': 200_000,
        })
        transfer.action_submit()
        # While pending, amount is on transfer hold at source, not yet at destination
        self.assertEqual(self.project_a.available_fund, 400_000)
        self.assertEqual(self.project_b.available_fund, 0)

        transfer.with_user(self.gm_user).action_gm_approve()
        transfer.with_user(self.md_user).action_md_approve()

        self.assertEqual(self.project_a.available_fund, 400_000)
        self.assertEqual(self.project_b.available_fund, 200_000)

    def test_07_transfer_blocked_if_exceeds_source_available(self):
        self._confirm_income(1_000_000, 'TXN-TRANSFER2')
        allocation = self.env['fund.allocation'].create({
            'fund_account_id': self.fund_account.id,
            'project_id': self.project_a.id,
            'amount': 100_000,
        })
        self._full_approve(allocation)

        transfer = self.env['fund.transfer'].create({
            'source_project_id': self.project_a.id,
            'destination_project_id': self.project_b.id,
            'amount': 500_000,
        })
        with self.assertRaises(ValidationError):
            transfer.action_submit()

    def test_08_transfer_source_cannot_equal_destination(self):
        with self.assertRaises(ValidationError):
            self.env['fund.transfer'].create({
                'source_project_id': self.project_a.id,
                'destination_project_id': self.project_a.id,
                'amount': 100,
            })

    # ------------------------------------------------------------
    # 4. Requisition + Bill (Sample demonstration steps 9-13)
    # ------------------------------------------------------------
    def test_09_requisition_and_partial_bills(self):
        self._confirm_income(1_000_000, 'TXN-REQ')

        # Allocate 600,000 to Project A, transfer 200,000 to Project B
        alloc_a = self.env['fund.allocation'].create({
            'fund_account_id': self.fund_account.id,
            'project_id': self.project_a.id,
            'amount': 600_000,
        })
        self._full_approve(alloc_a)

        transfer = self.env['fund.transfer'].create({
            'source_project_id': self.project_a.id,
            'destination_project_id': self.project_b.id,
            'amount': 200_000,
        })
        self._full_approve(transfer)
        self.assertEqual(self.project_b.available_fund, 200_000)

        # Requisition 150,000 for Project B
        requisition = self.env['fund.requisition'].create({
            'project_id': self.project_b.id,
            'amount': 150_000,
        })
        requisition.action_submit()
        self.assertEqual(self.project_b.requisition_hold, 150_000)
        self.assertEqual(self.project_b.available_fund, 50_000)

        requisition.with_user(self.gm_user).action_gm_approve()
        requisition.with_user(self.md_user).action_md_approve()
        self.assertEqual(requisition.state, 'approved')
        self.assertEqual(requisition.remaining_billable, 150_000)

        # Partial bill 100,000
        bill1 = self.env['fund.bill'].create({
            'requisition_id': requisition.id,
            'amount': 100_000,
        })
        bill1.action_post()
        requisition.invalidate_recordset()
        self.assertEqual(requisition.remaining_billable, 50_000)

        # Step 12: try to create another bill for 60,000 -> blocked
        bill2 = self.env['fund.bill'].create({
            'requisition_id': requisition.id,
            'amount': 60_000,
        })
        with self.assertRaises(ValidationError):
            bill2.action_post()

        # A bill of exactly 50,000 should succeed
        bill2.amount = 50_000
        bill2.action_post()
        requisition.invalidate_recordset()
        self.assertEqual(requisition.remaining_billable, 0)

    def test_10_requisition_blocked_if_exceeds_available_balance(self):
        self._confirm_income(1_000_000, 'TXN-REQ2')
        alloc_a = self.env['fund.allocation'].create({
            'fund_account_id': self.fund_account.id,
            'project_id': self.project_a.id,
            'amount': 100_000,
        })
        self._full_approve(alloc_a)

        requisition = self.env['fund.requisition'].create({
            'project_id': self.project_a.id,
            'amount': 500_000,
        })
        with self.assertRaises(ValidationError):
            requisition.action_submit()

    def test_11_requisition_for_one_project_cannot_be_billed_by_another(self):
        """Step 13 of sample demo: Project B's requisition cannot be used by Project A.

        The bill model's project_id is a related field mirroring the requisition's
        project — it cannot be independently set to Project A, so a bill against
        req_b is always for Project B by construction.
        """
        self._confirm_income(1_000_000, 'TXN-REQ3')

        alloc_a = self.env['fund.allocation'].create({
            'fund_account_id': self.fund_account.id,
            'project_id': self.project_a.id,
            'amount': 300_000,
        })
        self._full_approve(alloc_a)
        alloc_b = self.env['fund.allocation'].create({
            'fund_account_id': self.fund_account.id,
            'project_id': self.project_b.id,
            'amount': 300_000,
        })
        self._full_approve(alloc_b)

        req_b = self.env['fund.requisition'].create({
            'project_id': self.project_b.id,
            'amount': 100_000,
        })
        self._full_approve(req_b)

        bill = self.env['fund.bill'].create({
            'requisition_id': req_b.id,
            'amount': 50_000,
        })
        self.assertEqual(bill.project_id, self.project_b)
        self.assertNotEqual(bill.project_id, self.project_a)

    # ------------------------------------------------------------
    # 5. Approval authorization
    # ------------------------------------------------------------
    def test_12_only_gm_can_gm_approve(self):
        self._confirm_income(500_000, 'TXN-AUTH')
        allocation = self.env['fund.allocation'].create({
            'fund_account_id': self.fund_account.id,
            'project_id': self.project_a.id,
            'amount': 100_000,
        })
        allocation.action_submit()
        with self.assertRaises(UserError):
            # requester is not a GM approver
            allocation.with_user(self.requester).action_gm_approve()

    def test_13_md_cannot_approve_before_gm(self):
        self._confirm_income(500_000, 'TXN-AUTH2')
        allocation = self.env['fund.allocation'].create({
            'fund_account_id': self.fund_account.id,
            'project_id': self.project_a.id,
            'amount': 100_000,
        })
        allocation.action_submit()
        with self.assertRaises(UserError):
            allocation.with_user(self.md_user).action_md_approve()

    def test_14_repeated_approval_does_not_duplicate_effect(self):
        """Calling md_approve a second time should not be possible (state
        guard prevents duplicate fund movements)."""
        self._confirm_income(500_000, 'TXN-AUTH3')
        allocation = self.env['fund.allocation'].create({
            'fund_account_id': self.fund_account.id,
            'project_id': self.project_a.id,
            'amount': 100_000,
        })
        self._full_approve(allocation)
        self.assertEqual(self.project_a.total_allocated, 100_000)

        with self.assertRaises(UserError):
            allocation.with_user(self.md_user).action_md_approve()

        # Balance unchanged after the blocked repeat call
        self.assertEqual(self.project_a.total_allocated, 100_000)

    # ------------------------------------------------------------
    # 6. Negative amount / basic validation
    # ------------------------------------------------------------
    def test_15_amount_must_be_positive(self):
        with self.assertRaises(ValidationError):
            self.env['fund.allocation'].create({
                'fund_account_id': self.fund_account.id,
                'project_id': self.project_a.id,
                'amount': -100,
            })
        with self.assertRaises(ValidationError):
            self.env['fund.income'].create({
                'fund_account_id': self.fund_account.id,
                'amount': 0,
                'transaction_reference': 'ZERO',
            })

    # ------------------------------------------------------------
    # 7. NEW: Expense head allocation (tests the fix for expense_head path)
    # ------------------------------------------------------------
    def test_16_allocation_to_expense_head_does_not_crash(self):
        """FIX REGRESSION TEST: Allocating to an expense head previously caused
        TypeError in _get_fund_targets when calling `project_id | expense_head_id`
        because the two fields are different Odoo models."""
        self._confirm_income(200_000, 'TXN-EH')

        allocation = self.env['fund.allocation'].create({
            'fund_account_id': self.fund_account.id,
            'expense_head_id': self.expense_head.id,
            'amount': 100_000,
        })
        # This must NOT raise TypeError
        allocation.action_submit()
        self.assertEqual(allocation.state, 'submitted')

        allocation.with_user(self.gm_user).action_gm_approve()
        allocation.with_user(self.md_user).action_md_approve()
        self.assertEqual(allocation.state, 'approved')
        self.assertEqual(self.expense_head.total_allocated, 100_000)
        self.assertEqual(self.expense_head.available_fund, 100_000)

    # ------------------------------------------------------------
    # 8. NEW: Transfer involving expense head (mixed model target fix)
    # ------------------------------------------------------------
    def test_17_transfer_project_to_expense_head(self):
        """FIX REGRESSION TEST: A transfer from project to expense head
        previously caused TypeError in _get_fund_targets because the
        | operator cannot union project.project and expense.head records."""
        self._confirm_income(500_000, 'TXN-PT-EH')

        alloc = self.env['fund.allocation'].create({
            'fund_account_id': self.fund_account.id,
            'project_id': self.project_a.id,
            'amount': 300_000,
        })
        self._full_approve(alloc)

        transfer = self.env['fund.transfer'].create({
            'source_project_id': self.project_a.id,
            'destination_expense_head_id': self.expense_head.id,
            'amount': 100_000,
        })
        # This must NOT raise TypeError
        transfer.action_submit()
        self.assertEqual(self.project_a.transfer_hold, 100_000)

        transfer.with_user(self.gm_user).action_gm_approve()
        transfer.with_user(self.md_user).action_md_approve()
        self.assertEqual(transfer.state, 'approved')
        self.assertEqual(self.expense_head.incoming_transfers, 100_000)

    # ------------------------------------------------------------
    # 9. NEW: Bill against closed requisition must be blocked
    # ------------------------------------------------------------
    def test_18_bill_against_closed_requisition_blocked(self):
        """FIX: Bills cannot be posted against closed requisitions.
        Original code only checked state == 'approved'."""
        self._confirm_income(500_000, 'TXN-CLOSED')

        alloc = self.env['fund.allocation'].create({
            'fund_account_id': self.fund_account.id,
            'project_id': self.project_a.id,
            'amount': 200_000,
        })
        self._full_approve(alloc)

        req = self.env['fund.requisition'].create({
            'project_id': self.project_a.id,
            'amount': 100_000,
        })
        self._full_approve(req)

        # Close the requisition
        req.action_close()
        self.assertEqual(req.state, 'closed')

        # Attempting to post a bill against a closed requisition must be blocked.
        # NOTE: assertRaises() in Odoo 17's TransactionCase does not accept a
        # tuple of exception classes (unlike stdlib unittest). We catch either
        # ValidationError or UserError explicitly.
        bill = self.env['fund.bill'].create({
            'requisition_id': req.id,
            'amount': 50_000,
        })
        raised = False
        try:
            bill.action_post()
        except (ValidationError, UserError):
            raised = True
        self.assertTrue(raised, 'Posting a bill against a closed requisition must raise ValidationError or UserError')

    # ------------------------------------------------------------
    # 10. NEW: Duplicate txn reference race condition fix
    # ------------------------------------------------------------
    def test_19_duplicate_txn_ref_blocked_at_confirm_not_create(self):
        """FIX: Two draft records with the same ref are allowed in draft
        (to support pre-entry workflows) but the second one is blocked
        at confirmation time."""
        # First draft
        income1 = self.env['fund.income'].with_user(self.requester).create({
            'fund_account_id': self.fund_account.id,
            'amount': 50_000,
            'transaction_reference': 'RACE001',
        })
        # Second draft with same ref — should be allowed in draft
        income2 = self.env['fund.income'].with_user(self.requester).create({
            'fund_account_id': self.fund_account.id,
            'amount': 30_000,
            'transaction_reference': 'RACE001',
        })
        # Confirm first — succeeds
        income1.with_user(self.requester).action_confirm()
        self.assertEqual(income1.status, 'confirmed')

        # Confirm second — must be blocked
        with self.assertRaises(ValidationError):
            income2.with_user(self.requester).action_confirm()

    # ------------------------------------------------------------
    # 11. NEW: Bill reversal returns amount to requisition
    # ------------------------------------------------------------
    def test_20_bill_reversal_restores_remaining_billable(self):
        """Reversing a posted bill must restore the requisition's
        remaining_billable so the money is not lost."""
        self._confirm_income(500_000, 'TXN-REV')

        alloc = self.env['fund.allocation'].create({
            'fund_account_id': self.fund_account.id,
            'project_id': self.project_a.id,
            'amount': 200_000,
        })
        self._full_approve(alloc)

        req = self.env['fund.requisition'].create({
            'project_id': self.project_a.id,
            'amount': 100_000,
        })
        self._full_approve(req)

        bill = self.env['fund.bill'].create({
            'requisition_id': req.id,
            'amount': 80_000,
        })
        bill.action_post()
        req.invalidate_recordset()
        self.assertEqual(req.remaining_billable, 20_000)

        # Reverse the bill
        bill.action_reverse()
        req.invalidate_recordset()
        # remaining_billable must be restored
        self.assertEqual(req.remaining_billable, 100_000)

    # ------------------------------------------------------------
    # 12. NEW: Audit history captures previous_state
    # ------------------------------------------------------------
    def test_21_audit_history_captures_previous_state(self):
        """FIX: Every state transition must record previous_state in audit history."""
        self._confirm_income(300_000, 'TXN-HIST')
        allocation = self.env['fund.allocation'].create({
            'fund_account_id': self.fund_account.id,
            'project_id': self.project_a.id,
            'amount': 100_000,
        })
        # After create, history has one 'create' entry
        history = self.env['fund.approval.history'].search([
            ('model_name', '=', 'fund.allocation'),
            ('record_id', '=', allocation.id),
        ])
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0].action, 'create')

        # Submit — previous_state should be 'draft'
        allocation.action_submit()
        history = self.env['fund.approval.history'].search([
            ('model_name', '=', 'fund.allocation'),
            ('record_id', '=', allocation.id),
            ('action', '=', 'submit'),
        ])
        self.assertTrue(history, 'submit history entry must exist')
        self.assertEqual(history[0].previous_state, 'draft')
        self.assertEqual(history[0].state, 'submitted')

        # GM approve — previous_state should be 'submitted'
        allocation.with_user(self.gm_user).action_gm_approve()
        gm_hist = self.env['fund.approval.history'].search([
            ('model_name', '=', 'fund.allocation'),
            ('record_id', '=', allocation.id),
            ('action', '=', 'gm_approve'),
        ])
        self.assertTrue(gm_hist)
        self.assertEqual(gm_hist[0].previous_state, 'submitted')
        self.assertEqual(gm_hist[0].state, 'gm_approved')

    # ------------------------------------------------------------
    # 13. NEW: fund_account_id captured in income history
    # ------------------------------------------------------------
    def test_22_income_history_stores_fund_account(self):
        """FIX: fund_income history must record fund_account_id for filtering."""
        income = self.env['fund.income'].with_user(self.requester).create({
            'fund_account_id': self.fund_account.id,
            'amount': 50_000,
            'transaction_reference': 'TXN-ACC-HIST',
        })
        history = self.env['fund.approval.history'].search([
            ('model_name', '=', 'fund.income'),
            ('record_id', '=', income.id),
        ], limit=1)
        self.assertTrue(history)
        self.assertEqual(history[0].fund_account_id.id, self.fund_account.id)

    # ------------------------------------------------------------
    # 14. NEW: Only Fund Admin can cancel approved records
    # ------------------------------------------------------------
    def test_23_only_admin_can_cancel_approved_allocation(self):
        """FIX: Approved records can only be cancelled by Fund Administrator."""
        self._confirm_income(200_000, 'TXN-ADMCAN')
        allocation = self.env['fund.allocation'].create({
            'fund_account_id': self.fund_account.id,
            'project_id': self.project_a.id,
            'amount': 100_000,
        })
        self._full_approve(allocation)
        self.assertEqual(allocation.state, 'approved')

        # Regular user cannot cancel
        with self.assertRaises(UserError):
            allocation.with_user(self.requester).action_cancel()

        # GM/MD approver cannot cancel
        with self.assertRaises(UserError):
            allocation.with_user(self.gm_user).action_cancel()

    # ------------------------------------------------------------
    # 15. NEW: Configurable approver — assigned user must approve
    # ------------------------------------------------------------
    def test_24_assigned_approver_enforced(self):
        """FIX: When gm_approver_id is set, only that specific user can GM-approve."""
        self._confirm_income(200_000, 'TXN-ASSIGN')
        allocation = self.env['fund.allocation'].create({
            'fund_account_id': self.fund_account.id,
            'project_id': self.project_a.id,
            'amount': 50_000,
            'gm_approver_id': self.gm_user.id,  # specific approver assigned
        })
        allocation.action_submit()

        # md_user is in the GM group but is NOT the assigned gm_approver_id
        # Give md_user the GM group for this test
        grp_gm = self.env.ref('nn_fund_management.group_fund_gm_approver')
        self.md_user.write({'groups_id': [(4, grp_gm.id)]})

        # md_user should be blocked because gm_approver_id is gm_user
        with self.assertRaises(UserError):
            allocation.with_user(self.md_user).action_gm_approve()

        # gm_user is the assigned approver — should succeed
        allocation.with_user(self.gm_user).action_gm_approve()
        self.assertEqual(allocation.state, 'gm_approved')

# -*- coding: utf-8 -*-
import logging
from odoo import models, fields, api

_logger = logging.getLogger(__name__)


class FundTargetMixin(models.AbstractModel):
    """Shared computed balance fields for any 'allocation target'
    (project.project or expense.head).

    Concrete models must implement `_get_allocation_domain()`,
    `_get_requisition_domain()`, `_get_transfer_domains()`, and
    `_get_bill_domain()` returning search domains scoped to `self`.
    """
    _name = 'fund.target.mixin'
    _description = 'Fund Target Balance Mixin'

    # NOTE: These are intentionally NOT stored. Their dependency graph spans
    # multiple models (fund.allocation, fund.requisition, fund.transfer,
    # fund.bill) via dynamic search domains rather than direct field paths,
    # so Odoo's @api.depends cannot express them precisely for stored
    # computed fields. Computing on read keeps the values always-correct
    # and avoids stale stored balances — acceptable for the data volumes
    # of this module. (Documented as a known limitation/trade-off.)
    total_allocated = fields.Monetary(
        string='Total Allocated', compute='_compute_fund_balances',
        currency_field='currency_id')
    requisition_hold = fields.Monetary(
        string='Requisition Hold', compute='_compute_fund_balances',
        currency_field='currency_id')
    transfer_hold = fields.Monetary(
        string='Transfer Hold', compute='_compute_fund_balances',
        currency_field='currency_id')
    approved_unspent = fields.Monetary(
        string='Approved Unspent', compute='_compute_fund_balances',
        currency_field='currency_id')
    total_spent = fields.Monetary(
        string='Total Spent', compute='_compute_fund_balances',
        currency_field='currency_id')
    incoming_transfers = fields.Monetary(
        string='Incoming Transfers', compute='_compute_fund_balances',
        currency_field='currency_id')
    outgoing_transfers = fields.Monetary(
        string='Outgoing Transfers', compute='_compute_fund_balances',
        currency_field='currency_id')
    available_fund = fields.Monetary(
        string='Available Fund', compute='_compute_fund_balances',
        currency_field='currency_id')

    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        default=lambda self: self.env.company.currency_id)

    def _get_allocation_domain(self):
        raise NotImplementedError

    def _get_requisition_domain(self):
        raise NotImplementedError

    def _get_transfer_domains(self):
        """Return (incoming_domain, outgoing_domain) for fund.transfer."""
        raise NotImplementedError

    def _get_bill_domain(self):
        raise NotImplementedError

    def _invalidate_fund_balances(self):
        """Force recomputation of the (non-stored) balance fields on these
        records. Must be called by fund.allocation/requisition/transfer/bill
        whenever a state change affects a target's balances, because these
        fields have no @api.depends (their dependency graph spans other
        models via dynamic search domains, which @api.depends cannot
        express)."""
        self.invalidate_recordset([
            'total_allocated', 'requisition_hold', 'transfer_hold',
            'approved_unspent', 'total_spent', 'incoming_transfers',
            'outgoing_transfers', 'available_fund',
        ])

    def _compute_fund_balances(self):
        Allocation = self.env['fund.allocation']
        Requisition = self.env['fund.requisition']
        Transfer = self.env['fund.transfer']
        Bill = self.env['fund.bill']

        for rec in self:
            allocations = Allocation.search(rec._get_allocation_domain())
            total_allocated = sum(
                a.amount for a in allocations if a.state == 'approved'
            )

            requisitions = Requisition.search(rec._get_requisition_domain())
            requisition_hold = sum(
                r.amount for r in requisitions
                if r.state in ('submitted', 'gm_approved')
            )
            approved_unspent = sum(
                r.remaining_billable for r in requisitions
                if r.state in ('approved', 'closed')
            )

            incoming_domain, outgoing_domain = rec._get_transfer_domains()
            incoming = Transfer.search(incoming_domain)
            outgoing = Transfer.search(outgoing_domain)

            incoming_transfers = sum(t.amount for t in incoming if t.state == 'approved')
            outgoing_transfers = sum(t.amount for t in outgoing if t.state == 'approved')
            transfer_hold = sum(
                t.amount for t in outgoing
                if t.state in ('submitted', 'gm_approved')
            )

            bills = Bill.search(rec._get_bill_domain())
            total_spent = sum(b.amount for b in bills if b.state == 'posted')

            available = (
                total_allocated
                + incoming_transfers
                - outgoing_transfers
                - requisition_hold
                - transfer_hold
                - approved_unspent
                - total_spent
            )

            if available < 0:
                _logger.warning(
                    'fund.target.mixin: available_fund computed as %.2f (negative) '
                    'for %s id=%s. This may indicate a data-integrity issue or a '
                    'concurrent transaction. Clamping to 0.0 for display.',
                    available, rec._name, rec.id,
                )

            rec.total_allocated = total_allocated
            rec.requisition_hold = requisition_hold
            rec.transfer_hold = transfer_hold
            rec.approved_unspent = approved_unspent
            rec.total_spent = total_spent
            rec.incoming_transfers = incoming_transfers
            rec.outgoing_transfers = outgoing_transfers
            rec.available_fund = max(available, 0.0)

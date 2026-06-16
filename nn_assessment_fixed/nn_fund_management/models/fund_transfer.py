# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class FundTransfer(models.Model):
    _name = 'fund.transfer'
    _description = 'Fund Transfer between Projects / Expense Heads'
    _inherit = ['fund.approval.mixin', 'mail.thread', 'mail.activity.mixin']
    _order = 'request_date desc, id desc'

    name = fields.Char(
        string='Transfer Number', required=True, copy=False,
        readonly=True, default=lambda self: _('New'))

    source_project_id = fields.Many2one(
        'project.project', string='Source Project', tracking=True)
    source_expense_head_id = fields.Many2one(
        'expense.head', string='Source Expense Head', tracking=True)

    destination_project_id = fields.Many2one(
        'project.project', string='Destination Project', tracking=True)
    destination_expense_head_id = fields.Many2one(
        'expense.head', string='Destination Expense Head', tracking=True)

    amount = fields.Monetary(
        string='Amount', required=True, currency_field='currency_id', tracking=True)
    currency_id = fields.Many2one(
        'res.currency', default=lambda self: self.env.company.currency_id)
    reason = fields.Text(string='Reason')
    request_date = fields.Date(string='Request Date', default=fields.Date.context_today)
    requested_by = fields.Many2one(
        'res.users', string='Requested By',
        default=lambda self: self.env.user, tracking=True)
    company_id = fields.Many2one(
        'res.company', string='Company', required=True,
        default=lambda self: self.env.company)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('gm_approved', 'GM Approved'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='draft', tracking=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = (
                    self.env['ir.sequence'].next_by_code('fund.transfer') or _('New')
                )
        records = super().create(vals_list)
        records._check_single_source_destination()
        records._check_source_not_destination()
        records._check_amount_positive()
        for rec in records:
            rec._log_history('create')
        return records

    # ------------------------------------------------------------
    # Constraints
    # ------------------------------------------------------------
    @api.constrains(
        'source_project_id', 'source_expense_head_id',
        'destination_project_id', 'destination_expense_head_id',
    )
    def _check_single_source_destination(self):
        for rec in self:
            if bool(rec.source_project_id) == bool(rec.source_expense_head_id):
                raise ValidationError(_(
                    'A transfer must have exactly one source: Project or Expense Head.'))
            if bool(rec.destination_project_id) == bool(rec.destination_expense_head_id):
                raise ValidationError(_(
                    'A transfer must have exactly one destination: Project or Expense Head.'))

    @api.constrains(
        'source_project_id', 'source_expense_head_id',
        'destination_project_id', 'destination_expense_head_id',
    )
    def _check_source_not_destination(self):
        for rec in self:
            source = rec.source_project_id or rec.source_expense_head_id
            destination = rec.destination_project_id or rec.destination_expense_head_id
            if (source and destination
                    and source._name == destination._name
                    and source.id == destination.id):
                raise ValidationError(_('Source and destination cannot be the same.'))

    @api.constrains('amount')
    def _check_amount_positive(self):
        for rec in self:
            if rec.amount <= 0:
                raise ValidationError(_('Amount must be greater than zero.'))

    # ------------------------------------------------------------
    # Approval mixin implementation
    # ------------------------------------------------------------
    def _get_approval_amount(self):
        return self.amount

    def _get_history_context(self):
        """FIX: Supply source project/expense head for audit history."""
        return {
            'project_id': (self.source_project_id.id or self.destination_project_id.id
                           if (self.source_project_id or self.destination_project_id) else False),
            'expense_head_id': (self.source_expense_head_id.id or self.destination_expense_head_id.id
                                if (self.source_expense_head_id or self.destination_expense_head_id) else False),
        }

    def _get_source_target(self):
        return self.source_project_id or self.source_expense_head_id

    def _get_destination_target(self):
        return self.destination_project_id or self.destination_expense_head_id

    def _on_submit(self):
        for rec in self:
            source = rec._get_source_target()
            if rec.amount > source.available_fund:
                raise ValidationError(_(
                    'Transfer amount (%.2f) exceeds the available balance '
                    '(%.2f) of source "%s".'
                ) % (rec.amount, source.available_fund, source.display_name))
        return True

    def _on_approved(self):
        return True

    def _on_rejected_or_cancelled(self):
        return True

    def _get_fund_targets(self):
        """FIX: Collect source and destination targets safely without using |
        operator across different models."""
        return _MultiModelTargets(
            self.source_project_id or self.source_expense_head_id,
            self.destination_project_id or self.destination_expense_head_id,
        )


class _MultiModelTargets:
    """Lightweight wrapper to hold two targets of potentially different models
    so that _invalidate_related_targets can call _invalidate_fund_balances
    on each without trying to union them into a single recordset."""

    def __init__(self, source, destination):
        self._targets = [t for t in (source, destination) if t]

    def __bool__(self):
        return bool(self._targets)

    def _invalidate_fund_balances(self):
        for target in self._targets:
            if target:
                target._invalidate_fund_balances()

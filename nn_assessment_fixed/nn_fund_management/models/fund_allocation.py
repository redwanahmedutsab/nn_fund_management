# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class FundAllocation(models.Model):
    _name = 'fund.allocation'
    _description = 'Fund Allocation Request'
    _inherit = ['fund.approval.mixin', 'mail.thread', 'mail.activity.mixin']
    _order = 'request_date desc, id desc'

    name = fields.Char(
        string='Request Number', required=True, copy=False,
        readonly=True, default=lambda self: _('New'))
    fund_account_id = fields.Many2one(
        'fund.account', string='Fund Account', required=True, tracking=True)
    project_id = fields.Many2one('project.project', string='Project', tracking=True)
    expense_head_id = fields.Many2one('expense.head', string='Expense Head', tracking=True)

    amount = fields.Monetary(
        string='Amount', required=True, currency_field='currency_id', tracking=True)
    currency_id = fields.Many2one(
        'res.currency', default=lambda self: self.env.company.currency_id)
    purpose = fields.Text(string='Purpose')
    request_date = fields.Date(string='Request Date', default=fields.Date.context_today)
    requested_by = fields.Many2one(
        'res.users', string='Requested By',
        default=lambda self: self.env.user, tracking=True)
    attachment_ids = fields.Many2many('ir.attachment', string='Attachments')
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
                    self.env['ir.sequence'].next_by_code('fund.allocation') or _('New')
                )
        records = super().create(vals_list)
        records._check_single_target()
        records._check_amount_positive()
        for rec in records:
            rec._log_history('create')
        return records

    # ------------------------------------------------------------
    # Constraints
    # ------------------------------------------------------------
    @api.constrains('project_id', 'expense_head_id')
    def _check_single_target(self):
        for rec in self:
            if bool(rec.project_id) == bool(rec.expense_head_id):
                raise ValidationError(_(
                    'An allocation request must target exactly one of Project '
                    'or Expense Head, not both and not neither.'))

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
        """FIX: Supply fund_account, project, expense_head for audit history."""
        return {
            'fund_account_id': self.fund_account_id.id if self.fund_account_id else False,
            'project_id': self.project_id.id if self.project_id else False,
            'expense_head_id': self.expense_head_id.id if self.expense_head_id else False,
        }

    def _on_submit(self):
        """Block if requested amount exceeds available unassigned balance."""
        for rec in self:
            if rec.amount > rec.fund_account_id.unassigned_balance:
                raise ValidationError(_(
                    'Requested amount (%.2f) exceeds the available unassigned '
                    'balance (%.2f) of fund account "%s".'
                ) % (rec.amount, rec.fund_account_id.unassigned_balance,
                     rec.fund_account_id.name))
        return True

    def _on_approved(self):
        return True

    def _on_rejected_or_cancelled(self):
        return True

    def _get_fund_targets(self):
        if self.project_id:
            return self.project_id
        if self.expense_head_id:
            return self.expense_head_id
        return self.env['project.project']

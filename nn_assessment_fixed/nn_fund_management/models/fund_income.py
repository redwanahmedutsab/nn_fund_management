# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError


class FundIncome(models.Model):
    _name = 'fund.income'
    _description = 'Incoming Fund Transaction'
    _order = 'date desc, id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(
        string='Reference No.', required=True, copy=False,
        readonly=True, default=lambda self: _('New'))
    fund_account_id = fields.Many2one(
        'fund.account', string='Fund Account', required=True, tracking=True)
    date = fields.Date(
        string='Date', required=True, default=fields.Date.context_today)
    amount = fields.Monetary(
        string='Amount', required=True, currency_field='currency_id', tracking=True)
    currency_id = fields.Many2one(
        'res.currency', default=lambda self: self.env.company.currency_id)
    transaction_reference = fields.Char(
        string='Transaction Reference', required=True, tracking=True)
    source = fields.Char(string='Sender / Source')
    description = fields.Text(string='Description')
    attachment_ids = fields.Many2many('ir.attachment', string='Attachments')
    company_id = fields.Many2one(
        'res.company', string='Company', required=True,
        default=lambda self: self.env.company)

    status = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('pending_verification', 'Pending Verification'),
    ], string='Status', default='draft', tracking=True)

    # Bonus: bank-email integration link
    source_email_message_id = fields.Char(
        string='Source Email Message-ID', copy=False)

    def _log_income_history(self, action, previous_state=None, comment=False):
        self.env['fund.approval.history'].sudo().create({
            'model_name': self._name,
            'record_id': self.id,
            'res_model': self._name,
            'res_id_ref': '%s,%s' % (self._name, self.id),
            'action': action,
            'user_id': self.env.user.id,
            'previous_state': previous_state or '',
            'state': self.status,
            'amount': self.amount,
            'fund_account_id': self.fund_account_id.id if self.fund_account_id else False,
            'comment': comment or '',
        })

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('fund.income') or _('New')
        records = super().create(vals_list)
        for rec in records:
            rec._log_income_history('create')
        return records

    @api.constrains('amount')
    def _check_amount_positive(self):
        for rec in self:
            if rec.amount <= 0:
                raise ValidationError(_('Amount must be greater than zero.'))

    def _check_unique_txn_ref_on_confirm(self):
        """Check duplicate transaction reference at confirmation time."""
        for rec in self:
            if not rec.transaction_reference:
                continue
            duplicate = self.search([
                ('id', '!=', rec.id),
                ('fund_account_id', '=', rec.fund_account_id.id),
                ('transaction_reference', '=', rec.transaction_reference),
                ('status', 'in', ('confirmed', 'pending_verification')),
            ], limit=1)
            if duplicate:
                raise ValidationError(_(
                    'Transaction reference "%s" has already been used for this fund account '
                    '(see record %s).'
                ) % (rec.transaction_reference, duplicate.name))

    def action_confirm(self):
        for rec in self:
            if rec.status not in ('draft', 'pending_verification'):
                raise UserError(_('Only draft or pending-verification records can be confirmed.'))
            if not self.env.user.has_group('nn_fund_management.group_fund_finance_user'):
                raise UserError(_('Only Finance Users can confirm incoming funds.'))
            rec._check_unique_txn_ref_on_confirm()
            prev = rec.status
            rec.status = 'confirmed'
            rec._log_income_history('post', previous_state=prev)
        return True

    def action_set_pending_verification(self):
        """Move to Pending Verification (used by bank email integration)."""
        for rec in self:
            if rec.status != 'draft':
                raise UserError(_('Only draft records can be set to pending verification.'))
            prev = rec.status
            rec.status = 'pending_verification'
            rec._log_income_history('submit', previous_state=prev)
        return True

    def action_set_draft(self):
        for rec in self:
            if rec.status == 'confirmed':
                raise UserError(_(
                    'Confirmed income records cannot be reverted directly. '
                    'Use a reversal/cancellation entry instead.'))
            prev = rec.status
            rec.status = 'draft'
            rec._log_income_history('reset_draft', previous_state=prev)
        return True

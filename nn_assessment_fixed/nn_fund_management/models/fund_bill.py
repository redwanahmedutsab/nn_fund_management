# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError


class FundBill(models.Model):
    _name = 'fund.bill'
    _description = 'Fund Bill (against approved Requisition)'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'

    name = fields.Char(
        string='Bill Reference', required=True, copy=False,
        readonly=True, default=lambda self: _('New'))
    requisition_id = fields.Many2one(
        'fund.requisition', string='Requisition', required=True, tracking=True,
        domain=[('state', '=', 'approved')])
    project_id = fields.Many2one(
        related='requisition_id.project_id', store=True,
        string='Project', readonly=True)
    expense_head_id = fields.Many2one(
        related='requisition_id.expense_head_id', store=True,
        string='Expense Head', readonly=True)

    amount = fields.Monetary(
        string='Bill Amount', required=True, currency_field='currency_id', tracking=True)
    currency_id = fields.Many2one(
        'res.currency', default=lambda self: self.env.company.currency_id)
    date = fields.Date(string='Bill Date', default=fields.Date.context_today)
    description = fields.Text(string='Description')
    attachment_ids = fields.Many2many('ir.attachment', string='Attachments')
    company_id = fields.Many2one(
        'res.company', string='Company', required=True,
        default=lambda self: self.env.company)

    # Optional integration point with Odoo Vendor Bills (account.move)
    account_move_id = fields.Many2one(
        'account.move', string='Vendor Bill', copy=False, readonly=True)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('posted', 'Posted'),
        ('reversed', 'Reversed'),
    ], string='Status', default='draft', tracking=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = (
                    self.env['ir.sequence'].next_by_code('fund.bill') or _('New')
                )
        records = super().create(vals_list)
        for rec in records:
            rec._log_history('create')
        return records

    def _log_history(self, action, comment=False, previous_state=None):
        """FIX: Now captures previous_state and context fields."""
        self.env['fund.approval.history'].sudo().create({
            'res_model': self._name,
            'res_id_ref': '%s,%s' % (self._name, self.id),
            'model_name': self._name,
            'record_id': self.id,
            'action': action,
            'user_id': self.env.user.id,
            'previous_state': previous_state or '',
            'state': self.state,
            'amount': self.amount,
            'comment': comment or '',
            'project_id': self.project_id.id if self.project_id else False,
            'expense_head_id': self.expense_head_id.id if self.expense_head_id else False,
        })

    @api.constrains('amount')
    def _check_amount_positive(self):
        for rec in self:
            if rec.amount <= 0:
                raise ValidationError(_('Bill amount must be greater than zero.'))

    def _check_billable_limit_on_post(self):
        """Enforce bill cannot exceed remaining billable amount of the requisition."""
        for rec in self:
            req = rec.requisition_id
            if req.state not in ('approved',):
                raise ValidationError(_(
                    'Bills can only be posted against approved requisitions. '
                    'Requisition "%s" is currently "%s".'
                ) % (req.name, req.state))
            other_posted = sum(
                b.amount for b in req.bill_ids
                if b.state == 'posted' and b.id != rec.id
            )
            if other_posted + rec.amount > req.amount:
                raise ValidationError(_(
                    'This bill (%.2f) would make the total billed amount (%.2f) '
                    'exceed the approved requisition amount (%.2f).'
                ) % (rec.amount, other_posted + rec.amount, req.amount))

    def action_post(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_('Only draft bills can be posted.'))
            if rec.requisition_id.state not in ('approved',):
                raise UserError(_(
                    'Only approved requisitions can be used for bills. '
                    'This requisition is "%s".') % rec.requisition_id.state)
            rec._check_billable_limit_on_post()
            prev = rec.state
            rec.state = 'posted'
            rec._log_history('post', previous_state=prev)
            rec._invalidate_targets()
            req = rec.requisition_id
            req.invalidate_recordset(['billed_amount', 'remaining_billable'])
            if req.amount > 0 and req.remaining_billable / req.amount < 0.1:
                requester = req.requested_by
                if requester and hasattr(req, 'activity_schedule'):
                    activity_type = self.env.ref(
                        'mail.mail_activity_data_todo', raise_if_not_found=False)
                    if activity_type:
                        req.activity_schedule(
                            activity_type_id=activity_type.id,
                            summary=_('Requisition Almost Fully Used: %s') % req.name,
                            note=_('Requisition %s has only %.2f remaining billable amount.')
                                 % (req.name, req.remaining_billable),
                            user_id=requester.id,
                        )
        return True

    def action_reverse(self):
        for rec in self:
            if rec.state != 'posted':
                raise UserError(_('Only posted bills can be reversed.'))
            prev = rec.state
            rec.state = 'reversed'
            rec._log_history('reverse', previous_state=prev)
            rec._invalidate_targets()
        return True

    def _invalidate_targets(self):
        for rec in self:
            target = rec.project_id or rec.expense_head_id
            if target:
                target._invalidate_fund_balances()
            rec.requisition_id.invalidate_recordset(['billed_amount', 'remaining_billable'])

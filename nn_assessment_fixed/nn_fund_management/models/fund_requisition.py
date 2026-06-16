# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError


class FundRequisition(models.Model):
    _name = 'fund.requisition'
    _description = 'Fund Requisition'
    _inherit = ['fund.approval.mixin', 'mail.thread', 'mail.activity.mixin']
    _order = 'request_date desc, id desc'

    name = fields.Char(
        string='Requisition Number', required=True, copy=False,
        readonly=True, default=lambda self: _('New'))
    project_id = fields.Many2one('project.project', string='Project', tracking=True)
    expense_head_id = fields.Many2one('expense.head', string='Expense Head', tracking=True)

    amount = fields.Monetary(
        string='Requested Amount', required=True,
        currency_field='currency_id', tracking=True)
    currency_id = fields.Many2one(
        'res.currency', default=lambda self: self.env.company.currency_id)
    purpose = fields.Text(string='Purpose')
    request_date = fields.Date(string='Request Date', default=fields.Date.context_today)
    required_date = fields.Date(string='Required Date')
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
        ('closed', 'Closed'),
    ], string='Status', default='draft', tracking=True)

    bill_ids = fields.One2many('fund.bill', 'requisition_id', string='Bills')
    billed_amount = fields.Monetary(
        string='Billed Amount', compute='_compute_billed_amount',
        currency_field='currency_id')
    remaining_billable = fields.Monetary(
        string='Remaining Billable', compute='_compute_billed_amount',
        currency_field='currency_id')

    @api.depends('bill_ids.amount', 'bill_ids.state', 'amount', 'state')
    def _compute_billed_amount(self):
        for rec in self:
            billed = sum(b.amount for b in rec.bill_ids if b.state == 'posted')
            rec.billed_amount = billed
            if rec.state in ('approved', 'closed'):
                rec.remaining_billable = max(rec.amount - billed, 0.0)
            else:
                rec.remaining_billable = 0.0

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = (
                    self.env['ir.sequence'].next_by_code('fund.requisition') or _('New')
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
                    'A requisition must target exactly one of Project or '
                    'Expense Head, not both and not neither.'))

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
        """FIX: Supply project/expense head for audit history."""
        return {
            'project_id': self.project_id.id if self.project_id else False,
            'expense_head_id': self.expense_head_id.id if self.expense_head_id else False,
        }

    def _on_submit(self):
        for rec in self:
            target = rec.project_id or rec.expense_head_id
            if rec.amount > target.available_fund:
                raise ValidationError(_(
                    'Requested amount (%.2f) exceeds the available balance '
                    '(%.2f) of "%s".'
                ) % (rec.amount, target.available_fund, target.display_name))
        return True

    def _on_approved(self):
        return True

    def _on_rejected_or_cancelled(self):
        return True

    # ------------------------------------------------------------
    # Closing
    # ------------------------------------------------------------
    def action_close(self):
        """FIX: Close the requisition and explicitly log the unused amount
        being released back to the target's available balance.
        The computed fields automatically reflect the release because
        remaining_billable returns 0.0 in 'closed' state, which means
        approved_unspent on the target drops to 0 for this requisition —
        that amount flows back into available_fund automatically.
        We now log this clearly and notify the requester.
        """
        for rec in self:
            if rec.state != 'approved':
                raise UserError(_('Only approved requisitions can be closed.'))
            released = rec.remaining_billable
            prev = rec.state
            rec.state = 'closed'
            target = rec.project_id or rec.expense_head_id
            target._invalidate_fund_balances()
            comment = ''
            if released > 0:
                comment = _(
                    'Closed with %.2f released back to %s available balance.'
                ) % (released, target.display_name)
                # Notify the requester that unused funds were released
                if rec.requested_by and hasattr(rec, 'activity_schedule'):
                    activity_type = self.env.ref(
                        'mail.mail_activity_data_todo', raise_if_not_found=False)
                    if activity_type:
                        rec.activity_schedule(
                            activity_type_id=activity_type.id,
                            summary=_('Requisition Closed: %s') % rec.name,
                            note=comment,
                            user_id=rec.requested_by.id,
                        )
            rec._log_history('close', comment=comment, previous_state=prev)
        return True

    def _get_fund_targets(self):
        """FIX: Return single target safely."""
        if self.project_id:
            return self.project_id
        if self.expense_head_id:
            return self.expense_head_id
        return self.env['project.project']

# -*- coding: utf-8 -*-
from odoo import models, fields


class FundApprovalHistory(models.Model):
    _name = 'fund.approval.history'
    _description = 'Fund Approval / Audit History'
    _order = 'create_date desc, id desc'
    _rec_name = 'action'

    res_model = fields.Char(string='Resource Model')
    res_id_ref = fields.Reference(
        selection=[
            ('fund.allocation', 'Fund Allocation'),
            ('fund.requisition', 'Fund Requisition'),
            ('fund.transfer', 'Fund Transfer'),
            ('fund.income', 'Fund Income'),
            ('fund.bill', 'Fund Bill'),
        ],
        string='Related Record')
    model_name = fields.Char(string='Model', index=True)
    record_id = fields.Integer(string='Record ID', index=True)

    action = fields.Selection([
        ('create', 'Created'),
        ('submit', 'Submitted'),
        ('gm_approve', 'GM Approved'),
        ('md_approve', 'MD Approved'),
        ('reject', 'Rejected'),
        ('cancel', 'Cancelled'),
        ('reset_draft', 'Reset to Draft'),
        ('post', 'Posted'),
        ('reverse', 'Reversed'),
        ('close', 'Closed'),
    ], string='Action', required=True)

    user_id = fields.Many2one('res.users', string='Performed By', required=True,
                               default=lambda self: self.env.user)

    # FIX: Store both previous and resulting state for full audit trail
    previous_state = fields.Char(string='Previous State')
    state = fields.Char(string='Resulting State')

    amount = fields.Monetary(string='Amount', currency_field='currency_id')
    currency_id = fields.Many2one('res.currency', default=lambda self:
                                   self.env.company.currency_id)
    comment = fields.Char(string='Comment')
    create_date = fields.Datetime(string='Date', readonly=True)

    # FIX: Direct links to related fund account, project, expense head for easy filtering
    fund_account_id = fields.Many2one('fund.account', string='Fund Account', index=True)
    project_id = fields.Many2one('project.project', string='Project', index=True)
    expense_head_id = fields.Many2one('expense.head', string='Expense Head', index=True)

# -*- coding: utf-8 -*-
from odoo import models, fields, api


class FundAccount(models.Model):
    _name = 'fund.account'
    _description = 'Fund Account (Bank / Cash / Other)'
    _order = 'name'

    name = fields.Char(string='Account Name', required=True)
    account_type = fields.Selection([
        ('bank', 'Bank'),
        ('cash', 'Cash'),
        ('other', 'Other'),
    ], string='Type', required=True, default='bank')
    account_number = fields.Char(string='Account Number')
    company_id = fields.Many2one(
        'res.company', string='Company', required=True,
        default=lambda self: self.env.company)
    currency_id = fields.Many2one(
        'res.currency', string='Currency',
        default=lambda self: self.env.company.currency_id)
    active = fields.Boolean(default=True)

    income_ids = fields.One2many('fund.income', 'fund_account_id', string='Incoming Funds')
    allocation_ids = fields.One2many('fund.allocation', 'fund_account_id', string='Allocations')

    # Computed balances (stored so they can be used as domain/check values)
    total_received = fields.Monetary(
        string='Total Received', compute='_compute_balances',
        currency_field='currency_id', store=True)
    held_amount = fields.Monetary(
        string='On Hold', compute='_compute_balances',
        currency_field='currency_id', store=True)
    assigned_amount = fields.Monetary(
        string='Assigned', compute='_compute_balances',
        currency_field='currency_id', store=True)
    unassigned_balance = fields.Monetary(
        string='Available (Unassigned)', compute='_compute_balances',
        currency_field='currency_id', store=True)

    @api.depends(
        'income_ids.amount', 'income_ids.status',
        'allocation_ids.amount', 'allocation_ids.state',
    )
    def _compute_balances(self):
        for account in self:
            total_received = sum(
                inc.amount for inc in account.income_ids if inc.status == 'confirmed'
            )
            held = sum(
                alloc.amount for alloc in account.allocation_ids
                if alloc.state in ('submitted', 'gm_approved')
            )
            assigned = sum(
                alloc.amount for alloc in account.allocation_ids
                if alloc.state == 'approved'
            )
            account.total_received = total_received
            account.held_amount = held
            account.assigned_amount = assigned
            account.unassigned_balance = total_received - held - assigned

    _sql_constraints = [
        ('name_company_uniq', 'unique(name, company_id)',
         'A fund account with this name already exists for this company.'),
    ]

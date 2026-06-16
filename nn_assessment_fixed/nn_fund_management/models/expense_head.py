# -*- coding: utf-8 -*-
from odoo import models, fields


class ExpenseHead(models.Model):
    _name = 'expense.head'
    _description = 'Expense Head'
    _inherit = ['fund.target.mixin']
    _order = 'name'

    name = fields.Char(string='Name', required=True)
    code = fields.Char(string='Code')
    company_id = fields.Many2one(
        'res.company', string='Company', required=True,
        default=lambda self: self.env.company)
    active = fields.Boolean(default=True)
    notes = fields.Text(string='Notes')

    _sql_constraints = [
        ('name_company_uniq', 'unique(name, company_id)',
         'An expense head with this name already exists for this company.'),
    ]

    def _get_allocation_domain(self):
        return [('expense_head_id', '=', self.id), ('project_id', '=', False)]

    def _get_requisition_domain(self):
        return [('expense_head_id', '=', self.id), ('project_id', '=', False)]

    def _get_transfer_domains(self):
        incoming = [
            ('destination_expense_head_id', '=', self.id),
            ('destination_project_id', '=', False),
        ]
        outgoing = [
            ('source_expense_head_id', '=', self.id),
            ('source_project_id', '=', False),
        ]
        return incoming, outgoing

    def _get_bill_domain(self):
        return [('expense_head_id', '=', self.id), ('project_id', '=', False)]

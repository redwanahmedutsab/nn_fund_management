# -*- coding: utf-8 -*-
from odoo import models


class Project(models.Model):
    _name = 'project.project'
    _inherit = ['project.project', 'fund.target.mixin']

    def _get_allocation_domain(self):
        return [('project_id', '=', self.id), ('expense_head_id', '=', False)]

    def _get_requisition_domain(self):
        return [('project_id', '=', self.id), ('expense_head_id', '=', False)]

    def _get_transfer_domains(self):
        incoming = [
            ('destination_project_id', '=', self.id),
            ('destination_expense_head_id', '=', False),
        ]
        outgoing = [
            ('source_project_id', '=', self.id),
            ('source_expense_head_id', '=', False),
        ]
        return incoming, outgoing

    def _get_bill_domain(self):
        return [('project_id', '=', self.id), ('expense_head_id', '=', False)]

{
    'name': 'NN Fund Management',
    'version': '17.0.1.1.0',
    'category': 'Accounting/Finance',
    'summary': 'Fund Account, Allocation, Requisition, Transfer & Bill control with GM/MD approval workflow',
    'description': """
NN Fund Management
===================
Manages:
- Fund Accounts and Incoming Funds
- Fund Allocation to Projects / Expense Heads (GM -> MD approval)
- Fund Requisitions and Bills against requisitions
- Fund Transfers between projects/expense heads
- Computed available/held/assigned/spent balances
- Audit history of all financial actions
- Dashboard with key fund metrics
- Odoo activity notifications on workflow events
""",
    'author': 'Redwan',
    'website': '',
    'license': 'LGPL-3',
    'depends': ['base', 'mail', 'project', 'account'],
    'data': [
        'security/fund_security_groups.xml',
        'security/ir.model.access.csv',
        'security/fund_record_rules.xml',
        'views/fund_account_views.xml',
        'views/fund_income_views.xml',
        'views/expense_head_views.xml',
        'views/fund_allocation_views.xml',
        'views/fund_requisition_views.xml',
        'views/fund_bill_views.xml',
        'views/fund_transfer_views.xml',
        'views/project_views.xml',
        'views/fund_dashboard_views.xml',
        'views/fund_menus.xml',
        'data/ir_sequence_data.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'nn_fund_management/static/src/dashboard/dashboard.js',
            'nn_fund_management/static/src/dashboard/dashboard.xml',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
}

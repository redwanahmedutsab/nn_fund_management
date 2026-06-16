/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, useState } from "@odoo/owl";

class FundManagementDashboard extends Component {
    static template = "nn_fund_management.Dashboard";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");

        this.state = useState({
            loading: true,
            accounts: [],
            projects: [],
            expenseHeads: [],
            recentMovements: [],
            summary: {
                total_received: 0,
                total_held: 0,
                total_assigned: 0,
                total_available: 0,
                total_spent: 0,
            },
            pending_allocations: 0,
            pending_requisitions: 0,
            pending_transfers: 0,
        });

        onWillStart(async () => {
            await this._loadData();
        });
    }

    async _loadData() {
        const [accounts, allocPending, reqPending, xferPending,
               projects, expenseHeads, recentMovements] = await Promise.all([
            this.orm.searchRead(
                "fund.account", [],
                ["name", "account_type", "total_received", "held_amount",
                 "assigned_amount", "unassigned_balance", "currency_id"]
            ),
            this.orm.searchCount("fund.allocation", [["state", "in", ["submitted", "gm_approved"]]]),
            this.orm.searchCount("fund.requisition", [["state", "in", ["submitted", "gm_approved"]]]),
            this.orm.searchCount("fund.transfer", [["state", "in", ["submitted", "gm_approved"]]]),
            this.orm.searchRead(
                "project.project", [],
                ["name", "available_fund", "total_allocated", "total_spent",
                 "requisition_hold", "transfer_hold"],
                { limit: 20 }
            ),
            this.orm.searchRead(
                "expense.head", [],
                ["name", "available_fund", "total_allocated", "total_spent",
                 "requisition_hold", "transfer_hold"],
                { limit: 20 }
            ),
            this.orm.searchRead(
                "fund.approval.history", [],
                ["create_date", "model_name", "action", "user_id", "amount", "state"],
                { limit: 10, order: "create_date desc" }
            ),
        ]);

        this.state.accounts = accounts;
        this.state.pending_allocations = allocPending;
        this.state.pending_requisitions = reqPending;
        this.state.pending_transfers = xferPending;
        this.state.projects = projects;
        this.state.expenseHeads = expenseHeads;
        this.state.recentMovements = recentMovements;

        this.state.summary.total_received = accounts.reduce((s, a) => s + a.total_received, 0);
        this.state.summary.total_held = accounts.reduce((s, a) => s + a.held_amount, 0);
        this.state.summary.total_assigned = accounts.reduce((s, a) => s + a.assigned_amount, 0);
        this.state.summary.total_available = accounts.reduce((s, a) => s + a.unassigned_balance, 0);

        // Total spent = sum of total_spent across all projects + expense heads
        const projSpent = projects.reduce((s, p) => s + (p.total_spent || 0), 0);
        const ehSpent = expenseHeads.reduce((s, e) => s + (e.total_spent || 0), 0);
        this.state.summary.total_spent = projSpent + ehSpent;

        this.state.loading = false;
    }

    formatCurrency(amount) {
        return new Intl.NumberFormat(undefined, {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
        }).format(amount || 0);
    }

    formatDateTime(dt) {
        if (!dt) return '';
        return new Date(dt).toLocaleString();
    }

    actionLabel(action) {
        const MAP = {
            create: 'Created', submit: 'Submitted', gm_approve: 'GM Approved',
            md_approve: 'MD Approved', reject: 'Rejected', cancel: 'Cancelled',
            reset_draft: 'Reset to Draft', post: 'Posted', reverse: 'Reversed', close: 'Closed',
        };
        return MAP[action] || action;
    }

    openAllocations() { this.action.doAction("nn_fund_management.action_fund_allocation"); }
    openRequisitions() { this.action.doAction("nn_fund_management.action_fund_requisition"); }
    openTransfers() { this.action.doAction("nn_fund_management.action_fund_transfer"); }
}

registry.category("actions").add("fund_management.dashboard", FundManagementDashboard);

# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError


class FundApprovalMixin(models.AbstractModel):
    """Shared GM -> MD approval workflow.

    Inheriting models must:
      - define their own `state` selection that INCLUDES at minimum:
        draft, submitted, gm_approved, approved, rejected, cancelled
      - implement `_get_approval_amount(self)` returning the amount to validate
      - implement `_on_submit(self)` to place the amount on hold
      - implement `_on_approved(self)` to release/apply the amount
      - implement `_on_rejected_or_cancelled(self)` to return the amount to source
    """
    _name = 'fund.approval.mixin'
    _description = 'Fund Approval Mixin'

    gm_approver_id = fields.Many2one(
        'res.users', string='GM Approver', tracking=True,
        help='User configured to approve at GM level for this record.')
    md_approver_id = fields.Many2one(
        'res.users', string='MD Approver', tracking=True,
        help='User configured to approve at MD level for this record.')

    gm_approval_date = fields.Datetime(string='GM Approval Date', readonly=True)
    md_approval_date = fields.Datetime(string='MD Approval Date', readonly=True)
    gm_comment = fields.Char(string='GM Comment')
    md_comment = fields.Char(string='MD Comment')

    approval_history_ids = fields.One2many(
        'fund.approval.history', 'res_id_ref', string='Approval History',
        compute='_compute_approval_history')

    # ------------------------------------------------------------
    # Helpers to be overridden by concrete models
    # ------------------------------------------------------------
    def _get_approval_amount(self):
        raise NotImplementedError

    def _on_submit(self):
        """Called once, when moving draft -> submitted. Place amount on hold."""
        raise NotImplementedError

    def _on_gm_approved(self):
        """Optional hook for GM-level side effects. Default: nothing."""
        return True

    def _on_approved(self):
        """Called once, when MD approves. Apply the final effect."""
        raise NotImplementedError

    def _on_rejected_or_cancelled(self):
        """Called once, when rejected/cancelled after submission. Release hold."""
        raise NotImplementedError

    def _check_gm_approver(self, user):
        # FIX: If a specific gm_approver_id is assigned on the record, that user
        # must approve. If none is assigned, fall back to anyone in the GM group.
        if self.gm_approver_id:
            return user == self.gm_approver_id
        return user.has_group('nn_fund_management.group_fund_gm_approver')

    def _check_md_approver(self, user):
        # FIX: Same logic for MD — respect the assigned approver if set.
        if self.md_approver_id:
            return user == self.md_approver_id
        return user.has_group('nn_fund_management.group_fund_md_approver')

    def _get_fund_targets(self):
        """Return the project.project or expense.head recordset (never both at
        once) whose non-stored balance fields must be invalidated after this
        record's state changes.
        """
        return self.env['fund.target.mixin']

    def _invalidate_related_targets(self):
        for rec in self:
            targets = rec._get_fund_targets()
            if targets:
                targets._invalidate_fund_balances()
            if hasattr(rec, 'fund_account_id') and rec.fund_account_id:
                rec.fund_account_id.invalidate_recordset([
                    'total_received', 'held_amount', 'assigned_amount', 'unassigned_balance',
                ])

    def _get_history_context(self):
        """Return extra context fields (fund_account_id, project_id, expense_head_id)
        to store on the audit history record. Override in concrete models."""
        return {}

    def _log_history(self, action, comment=False, previous_state=None):
        """FIX: Now captures previous_state and related context fields."""
        ctx = self._get_history_context()
        self.env['fund.approval.history'].sudo().create({
            'res_model': self._name,
            'res_id_ref': '%s,%s' % (self._name, self.id),
            'model_name': self._name,
            'record_id': self.id,
            'action': action,
            'user_id': self.env.user.id,
            'previous_state': previous_state or '',
            'state': self.state,
            'amount': self._get_approval_amount(),
            'comment': comment or '',
            'fund_account_id': ctx.get('fund_account_id', False),
            'project_id': ctx.get('project_id', False),
            'expense_head_id': ctx.get('expense_head_id', False),
        })

    def _compute_approval_history(self):
        for rec in self:
            rec.approval_history_ids = self.env['fund.approval.history'].search([
                ('model_name', '=', rec._name),
                ('record_id', '=', rec.id),
            ])

    def _get_approver_users(self, group_xml_id):
        """Return all users in a given security group."""
        group = self.env.ref(group_xml_id, raise_if_not_found=False)
        if not group:
            return self.env['res.users']
        return group.users

    def _notify_approvers(self, group_xml_id, summary, note=False):
        """Schedule an Odoo activity for all users in a group."""
        if not hasattr(self, 'activity_schedule'):
            return
        approvers = self._get_approver_users(group_xml_id)
        activity_type = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
        if not activity_type:
            return
        for user in approvers:
            self.activity_schedule(
                activity_type_id=activity_type.id,
                summary=summary,
                note=note or '',
                user_id=user.id,
            )

    # ------------------------------------------------------------
    # Workflow actions — all capture previous_state before changing it
    # ------------------------------------------------------------
    def action_submit(self):
        for rec in self:
            if rec.state != 'draft':
                raise UserError(_('Only draft records can be submitted.'))
            if rec._get_approval_amount() <= 0:
                raise ValidationError(_('Amount must be greater than zero.'))
            prev = rec.state
            rec._on_submit()
            rec.state = 'submitted'
            rec._log_history('submit', previous_state=prev)
            rec._invalidate_related_targets()
            if hasattr(rec, 'activity_schedule'):
                rec._notify_approvers(
                    'nn_fund_management.group_fund_gm_approver',
                    _('GM Approval Required: %s') % rec.display_name,
                    _('A new %s has been submitted and requires your GM approval.') % rec._description,
                )
        return True

    def action_gm_approve(self, comment=False):
        for rec in self:
            if rec.state != 'submitted':
                raise UserError(_('GM approval is only allowed for submitted records.'))
            if not rec._check_gm_approver(self.env.user):
                raise UserError(_('You are not authorized to approve at GM level.'))
            if rec.create_uid.id == self.env.user.id and not self.env.user.has_group(
                    'nn_fund_management.group_fund_admin'):
                raise UserError(_('You cannot approve your own request.'))
            prev = rec.state
            rec._on_gm_approved()
            rec.write({
                'state': 'gm_approved',
                'gm_approver_id': self.env.user.id,
                'gm_approval_date': fields.Datetime.now(),
                'gm_comment': comment or '',
            })
            rec._log_history('gm_approve', comment, previous_state=prev)
            if hasattr(rec, 'activity_schedule'):
                rec._notify_approvers(
                    'nn_fund_management.group_fund_md_approver',
                    _('MD Approval Required: %s') % rec.display_name,
                    _('GM has approved %s. MD approval is now required.') % rec.display_name,
                )
        return True

    def action_md_approve(self, comment=False):
        for rec in self:
            if rec.state != 'gm_approved':
                raise UserError(_('MD approval requires prior GM approval.'))
            if not rec._check_md_approver(self.env.user):
                raise UserError(_('You are not authorized to approve at MD level.'))
            if rec.create_uid.id == self.env.user.id and not self.env.user.has_group(
                    'nn_fund_management.group_fund_admin'):
                raise UserError(_('You cannot approve your own request.'))
            prev = rec.state
            rec._on_approved()
            rec.write({
                'state': 'approved',
                'md_approver_id': self.env.user.id,
                'md_approval_date': fields.Datetime.now(),
                'md_comment': comment or '',
            })
            rec._log_history('md_approve', comment, previous_state=prev)
            rec._invalidate_related_targets()
            if hasattr(rec, 'activity_schedule') and hasattr(rec, 'requested_by') and rec.requested_by:
                activity_type = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
                if activity_type:
                    rec.activity_schedule(
                        activity_type_id=activity_type.id,
                        summary=_('Approved: %s') % rec.display_name,
                        note=_('Your request %s has been fully approved.') % rec.display_name,
                        user_id=rec.requested_by.id,
                    )
        return True

    def action_reject(self, comment=False):
        for rec in self:
            if rec.state not in ('submitted', 'gm_approved'):
                raise UserError(_('Only submitted or GM-approved records can be rejected.'))
            prev = rec.state
            rec._on_rejected_or_cancelled()
            rec.write({'state': 'rejected'})
            rec._log_history('reject', comment, previous_state=prev)
            rec._invalidate_related_targets()
            if hasattr(rec, 'activity_schedule') and hasattr(rec, 'requested_by') and rec.requested_by:
                activity_type = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
                if activity_type:
                    rec.activity_schedule(
                        activity_type_id=activity_type.id,
                        summary=_('Rejected: %s') % rec.display_name,
                        note=_('Your request %s has been rejected. Comment: %s') % (
                            rec.display_name, comment or _('No comment')),
                        user_id=rec.requested_by.id,
                    )
        return True

    def action_cancel(self):
        for rec in self:
            if rec.state in ('approved',):
                # FIX: Only Fund Administrator can cancel approved records
                if not self.env.user.has_group('nn_fund_management.group_fund_admin'):
                    raise UserError(_(
                        'Approved records cannot be cancelled. '
                        'Only a Fund Administrator can cancel approved transactions.'))
                # Allow admin to cancel approved records
                rec._on_rejected_or_cancelled()
                rec.write({'state': 'cancelled'})
                rec._log_history('cancel', previous_state='approved')
                rec._invalidate_related_targets()
            elif rec.state in ('submitted', 'gm_approved'):
                prev = rec.state
                rec._on_rejected_or_cancelled()
                rec.write({'state': 'cancelled'})
                rec._log_history('cancel', previous_state=prev)
                rec._invalidate_related_targets()
            else:
                prev = rec.state
                rec.write({'state': 'cancelled'})
                rec._log_history('cancel', previous_state=prev)
        return True

    def action_reset_draft(self):
        for rec in self:
            if rec.state not in ('rejected', 'cancelled'):
                raise UserError(_('Only rejected or cancelled records can be reset to draft.'))
            prev = rec.state
            rec.write({
                'state': 'draft',
                'gm_approver_id': False,
                'md_approver_id': False,
                'gm_approval_date': False,
                'md_approval_date': False,
                'gm_comment': False,
                'md_comment': False,
            })
            rec._log_history('reset_draft', previous_state=prev)
        return True

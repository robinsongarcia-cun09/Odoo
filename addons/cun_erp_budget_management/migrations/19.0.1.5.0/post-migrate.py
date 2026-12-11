from odoo import api, Command, SUPERUSER_ID


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    prefix = "cun_erp_budget_management.group_budget_"
    old = env.ref(prefix + "finance", raise_if_not_found=False)
    if not old:
        return
    manager = env.ref(prefix + "manager")
    reviewer = env.ref(prefix + "reviewer")
    basic = env.ref(prefix + "user")
    # Finance-only accounts are NOT silently granted catalog administration.
    for user in old.user_ids:
        role = manager if manager in user.all_group_ids else reviewer
        user.write({"group_ids": [Command.unlink(old.id), Command.link(role.id)]})
    # Normalize explicit memberships of the three hierarchical roles.
    for user in (manager.user_ids | reviewer.user_ids):
        if manager in user.all_group_ids:
            user.write({"group_ids": [Command.unlink(reviewer.id), Command.unlink(basic.id)]})
        elif reviewer in user.all_group_ids:
            user.write({"group_ids": [Command.unlink(basic.id)]})

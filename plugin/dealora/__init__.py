"""Dealora: turns a Hermes profile into a 24/7 sales employee with one lifelong main session.

- Prospect list and the owner's own mailbox: she sends over SMTP, replies are read over IMAP
- A unified inbox: every trigger becomes an event, fed into the main session one at a time
- An agenda only the employee edits, work orders for the sub-agents she dispatches
- Rules the model can't skip: a next step for every company being worked, no duplicate
  first email, guardrails on the terminal, a daily spend cap
- A scheduler thread in the gateway process that keeps all of it moving, plus workbench RPC

Design: docs/design-notes/backend-rework-plan.md.
"""

from __future__ import annotations

import logging

from . import clock, core, hermes_bridge, hooks, mailer, purpose, rpc, scheduler, schemas, telegram, telegram_bot, tools, worklog

logger = logging.getLogger(__name__)

TOOLSET = "dealora"


def _write_worklog() -> None:
    worklog.write(core.store(), core.worklog_dir(), currency=core.currency())


def register(ctx):
    core.init(ctx)
    for schema in schemas.ALL:
        ctx.register_tool(name=schema["name"], toolset=TOOLSET, schema=schema, handler=tools.HANDLERS[schema["name"]])
    for name, handler in hooks.HOOKS.items():
        ctx.register_hook(name, handler)

    register_middleware = getattr(ctx, "register_middleware", None)
    if register_middleware and core.setting("purpose_field"):
        register_middleware("llm_request", purpose.add_fields)
        register_middleware("tool_request", purpose.strip_fields)

    # The boss's Telegram: the runtime's adapter receives (switched on by TELEGRAM_BOT_TOKEN in the
    # profile's .env); the decision buttons come to the plugin's own handler.
    telegram.use_proxy(telegram.proxy_of(core.hermes_home()))
    register_telegram_handler = getattr(ctx, "register_telegram_handler", None)
    if register_telegram_handler:
        register_telegram_handler(telegram_bot.handlers)

    register_rpc = getattr(ctx, "register_rpc", None)
    if register_rpc:
        for name, handler in rpc.METHODS.items():
            register_rpc(name, _rpc(handler))

    engine = scheduler.Engine(core.store(), hermes_bridge, core.hermes_home(), core.setting, worklog=_write_worklog,
                              mail=mailer.kick)
    core.set_engine(engine)
    if core.setting("scheduler"):
        status = scheduler.start(engine, core.data_dir() / "scheduler.lock")
    else:
        status = "off by setting"
    logger.info("dealora: loaded for profile %s (scheduler: %s, time zone %s)", core.profile(), status, clock.zone())


def _rpc(handler):
    def call(params, *, session_id=None, **kwargs):
        return handler(params or {}, session_id=session_id, **kwargs)
    call.__name__ = handler.__name__
    return call

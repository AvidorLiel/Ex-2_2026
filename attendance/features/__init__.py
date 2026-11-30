"""Feature modules. Each <name>.py has register(app, ctx): it adds its own Flask Blueprint,
its own SQLite tables (in ctx.db_path) and optionally ctx.report_sheets hooks.
app.create_app() loads every module here automatically, so a new feature needs no edit
of app.py. The matching page scripts live in static/plugins/<name>.<page>.js."""

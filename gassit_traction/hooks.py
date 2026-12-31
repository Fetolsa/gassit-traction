app_name = "gassit_traction"
app_title = "The Gassit Way"
app_publisher = "Fetolsa Systems Limited"
app_description = "The Gassit Way: how Gassit runs, on EOS, inside OyaSync/ERPNext"
app_email = "tolu@gassit.ng"
app_license = "Proprietary"

# The React PWA is built into public/frontend and served at /traction
website_route_rules = [
    {"from_route": "/traction/guest", "to_route": "meet"},  # guests join one call from a link, no account
    {"from_route": "/traction/<path:app_path>", "to_route": "traction"},
]

after_install = "gassit_traction.install.after_install"
after_migrate = "gassit_traction.install.after_migrate"

doc_events = {
    "Scorecard Entry": {"validate": "gassit_traction.eos.scorecard.validate_entry"},
}

scheduler_events = {
    # Times are the site's time zone, which must be Africa/Lagos
    "cron": {
        "30 23 * * 0": ["gassit_traction.eos.scorecard.fill_last_week"],   # Sunday 23:30
        "0 6 * * 1": ["gassit_traction.eos.scorecard.fill_catch_up"],     # Monday 06:00 catch-up
        "0 16 * * 5": ["gassit_traction.eos.reminders.numbers_due"],       # Friday 16:00
        "0 7 * * *": ["gassit_traction.eos.reminders.daily"],              # input due, to-dos due, L10 day
        "5 * * * *": ["gassit_traction.eos.nudge.run"],                    # nudges, every hour
        "*/5 * * * *": ["gassit_traction.eos.meetings.remind"],            # "starts in 30 minutes" and "starting now"
        "30 7 * * 1": ["gassit_traction.eos.nudge.weekly"],                # Monday: which medium works
        "15 3 * * *": ["gassit_traction.api.voice.purge_old_audio"],       # meeting audio kept 30 days
    },
}

fixtures = []

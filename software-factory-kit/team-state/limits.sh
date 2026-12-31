# Every time limit of the kit, in seconds: the one table. Shell reads it as it is, Python reads it with team_settings.LIMITS. build31.py writes the
# copy that the hooks read (.claude/hooks/limits.sh) and the limits of the hooks in .claude/settings.json from it; nobody types them there.
# A line that ends with "of:" names every wait of that hook, each as often as it can happen; test-hooks.sh adds them up, and they stay under the limit.
LIMIT_FIRST=20       # the first fetch of the state, when a folder has none yet
LIMIT_FETCH=15       # one look at the shared copy
LIMIT_PROBE=10       # the project's command that says how much of the usage limit is used
LIMIT_DOCTOR=20      # the daily look of the doctor
LIMIT_HOOK_SAVE=40   # one save inside a hook; what it does not finish the next save takes
LIMIT_LOCAL=15       # what the tool computes here during one hook, all calls together
LIMIT_GIT=15         # one question of the tool to git, which may reach the server
LIMIT_SAVE=120       # how long a save tries again while others save first
LIMIT_LOCK=15        # how long a save waits for another program of git in its folder
LIMIT_QUEUE=60       # legacy queue interval for earlier installed callers
LIMIT_ROW=900        # the same where the shared copy is a folder of this computer: no save goes on without its place there
LIMIT_CHECK=600      # one check command, where checks.time_limit_seconds names no other
HOOK_START=150       # of: LIMIT_FIRST LIMIT_FETCH LIMIT_PROBE LIMIT_HOOK_SAVE LIMIT_DOCTOR LIMIT_LOCAL
HOOK_TURN=60         # of: LIMIT_FETCH LIMIT_PROBE LIMIT_LOCAL
HOOK_GUARD=90        # of: LIMIT_GIT LIMIT_GIT LIMIT_GIT LIMIT_LOCAL; its questions to git share what is left of it
HOOK_COMPACT=30      # of: LIMIT_LOCAL
HOOK_STOP=3600       # of: LIMIT_PROBE LIMIT_FETCH LIMIT_HOOK_SAVE LIMIT_LOCAL; with wait_seconds it goes on looking, by the clock, until one more look would not fit

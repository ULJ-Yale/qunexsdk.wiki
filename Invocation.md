# Invocation — sessions and parameters

[TOC]

Before a QuNex command runs, three things have to be settled: which sessions it
acts on, what value each of its parameters has, and where each of those values
came from. This page is the working guide to that machinery: the ideas you need,
the calls you will use, the rules that hold across the code base, and the mistakes
that are easy to make.

For the full account — every entry point, the dispatch order and why it is that
order, and the container splice — see
[The QuNex invocation whitepaper](Whitepaper-Invocation). Command types and the
registry are covered in [Command registry and command
types](Command-registry); the classes themselves in [Developer utilities and
classes](Developer-utilities).

# The ideas you need

**Three parameters say which sessions.** `--batchfile` is the path to the batch
file, `--sessions` selects within it by id or glob pattern, and `--filter` selects
within it by a `<key>:<value>` pair of the session's own entry. They mean the same
thing at every entry point and for every command.

**One parser reads them.** `general/batch_io.py` is the only implementation of
"read a batch file and pick sessions out of it" in the suite.
`gc.resolve_sessions()` is how QuNex code calls it.

**Parameters arrive in tiers.** The defaults, then the batch file's header, then a
recipe, then the command line, then what the batch file says for that individual
session. Each tier fills a parameter in; it never overrides one stated above it.
One value is derived rather than stated: a sessions folder no tier names is the
`sessions` folder of the study folder one does name, reported as `studyfolder`.

**The tiers are merged once, above the dispatch.** `gmri.runCommand` merges them
before it decides anything else, so every command class starts from the same
dictionary — and so does the logging, because a batch file can name a different
study.

**Every value carries its origin.** A parallel `sources` dictionary names the tier
each value came from, and every run prints that as a table before the command
runs.

**A batch file is not a request to run over its sessions.** It is also where the
header comes from, and every command can use the header. `qunex import_dicom
--batchfile=b.txt` picks `--unzip` and `--gzip` up from the header and runs once.

**The study folder is the root.** `--studyfolder` names the study, and the
sessions are in its `sessions` folder unless `--sessionsfolder` names another one
— on the command line, in the batch file header or in a recipe — which then
always wins. With neither, the current folder is the sessions folder. A study
folder nobody named is the folder a named sessions folder is in; with neither
named, it is the study marked by `.qunexstudy` at or above the current folder,
else the current folder's parent. The layout is written down once, in
`general/folders.py`.

**A run that knows its study works in it.** A study named in any tier — the
command line, then a recipe, then the batch file header — or the folder a named
sessions folder is in is the folder every relative path the run is given is
taken from: `gmri` enters it before it dispatches, so the command and every
script, MATLAB session and tool it starts inherit it. A study found only by its
marker does not count, and neither does one that does not exist yet (a folder
holding nothing but QuNex's logs counts as not existing) or one the command
creates; `run_recipe` stays where it was started, and each of its steps enters
its own study. `--studyfolder` itself is taken from the folder the run was
started in, and so are the files read before the study is known — the batch
file, a `.list` and the recipe file — unless the command line names the study.

**A session's folders are recorded relative to the session's own folder.** A
session file or a batch file says `hcp: hcp`, not an absolute path, so a study can
be moved without being edited. The value is read back against
`<sessionsfolder>/<session id>`; an absolute one, as every older study holds, is
used as it is.

# Getting the sessions

``` python
import qx_utilities.general.core as gc

# the single entry point for "which batch file, which sessions"
sessions, header = gc.resolve_sessions(
    batchfile=options["batchfile"],       # the path to the batch file
    sessions=options["sessions"],         # ids or globs, selecting within it
    filter=options.get("filter"),         # <key>:<value> criteria
    # settled by merge_options: --sessionsfolder, else <studyfolder>/sessions
    sessionsfolder=options["sessionsfolder"],
    command="my_command",                 # named in the error if this fails
)
```

It returns a pair: a `SessionList` of the selected sessions, and the parameters
the batch file's header states. A batch file that is absent or unreadable is
always an error, raised as `ge.CommandFailed` tagged with the command.

If there is no batch file, `--sessions` names the sessions themselves — matched
against the folders in `sessionsfolder` when one is given, and taken as plain ids
when it is not.

Given a `sessionsfolder`, `resolve_sessions` also makes the folders each session
record names (`hcp`, `raw_data`, ...) absolute, against
`<sessionsfolder>/<session id>`.
`batch_io` itself returns them as written. Pass `resolve_folders=False` when you
do not know the sessions folder yet, and call
`gf.resolve_sessions_folders(sessions, sessionsfolder)` once you do.

Inside `gmri` this call has already been made, and the result is handed to the
dispatch. `gmri` makes it with `resolve_folders=False`, because the header it
reads can still name the sessions folder, and resolves the sessions' folders
after the merge, against `options["sessionsfolder"]`. You need
`resolve_sessions` when you are writing something that reads sessions on its own
account.

# Matching and filtering

**Session ids and filter values are globs**, matched with `fnmatch.fnmatchcase`:
`*` for any characters, `?` for one, `[abc]` for one of a set. `--sessions=S1`
selects `S1` alone; `--sessions='S1*'` selects `S1`, `S10` and `S11`.

**A session specification splits on commas or spaces**, so these are the same
request. A pipe still splits one too, for backwards compatibility only: nothing
documents or writes it.

``` bash
--sessions='S01,S02'
--sessions='S01 S02'
```

**A filter joins `<key>:<value>` pairs** with `|` for OR or `&` for AND, one
operator at a time:

``` bash
--filter="group:control"                 # one criterion
--filter="group:control|group:patient"   # either
--filter="group:patient&task:rest"       # both
```

An empty `--sessions` or `--filter` selects everything.

# The tiers, and where they are merged

| # | Tier | Reported as | Written in |
|---|---|---|---|
| 1 | the defaults | `default` | `process.arglist` |
| 2 | the batch file header | `batch file` | the `--parameter: value` block at the top of a batch file |
| 3 | a recipe | `recipe`, `recipe run` | the recipe YAML, or the call that started it |
| 4 | the command line | `command line` | what the user typed |
| – | derived: a sessions folder no tier names | `studyfolder` | `<studyfolder>/sessions`, from a study folder tiers 2 to 4 name |
| 5 | the session's own entry | `batch file (session)` | the `_key:` / `--key:` lines in one session's block |

Tiers 1 to 4 are merged once per invocation, in `gmri.runCommand`. Tier 5 is
applied by `gp.run` as each session is reached, through `gcs.update_options`.

``` python
# the merge, once, above the dispatch
options, sources, stated = gp.merge_options(command, args, batch_header)
```

The merge also settles the two folders. When no tier names `sessionsfolder` and
one names `studyfolder`, the sessions folder is `<studyfolder>/sessions`, and its
source is `studyfolder` (`gcs.FROM_STUDYFOLDER`). A sessions folder stated in any
tier wins; with neither named it is the current folder, and its source stays
`default`. `options["studyfolder"]` is always set: the one stated, else the
folder a stated sessions folder is in; with neither named, the study
`gf.find_study` finds at or above the current folder (the first carrying a
`.qunexstudy` or `.mnapstudy` marker), else the current folder's parent. Both are
absolute: a stated study folder is taken from the current folder, and a relative
sessions folder from the study any tier names, else from the current folder
(`bio.run_path`). A blank value, as from a variable that expanded to nothing,
names nothing and leaves the one a lower tier names. A study folder nobody named
stays `default`, so it is never filled into a command as if somebody had named
it.

Three dictionaries come back, and knowing which one you want matters:

* **`options`** — the merged values, recoded by the `arglist` converters. This is
  what a **processing** command is handed.
* **`sources`** — the same keys, each naming the tier its value came from.
* **`stated`** — what the tiers actually wrote, before the converters ran. This is
  what a command **called with parameters** is filled from. A derived sessions
  folder is in it as well, its source not being `default`, so a command that
  declares `sessionsfolder` is handed it whether the run named the sessions
  folder or only the study.

The distinction is not cosmetic. A header's `overwrite: yes` is the bool `True` in
`options` and the string `"yes"` in `stated`. A processing command documents
`overwrite` as a bool; a utility command's signature says `overwrite="no"` and its
body does `overwrite.lower() == "yes"`. Filling the bool into that signature is an
`AttributeError`.

# Narrowing to what a command accepts

``` python
# what the tiers stated that this command declares, and what it does not
filled, dropped = gcs.select_parameters(stated, sources, qx_command)
```

**Only stated values come back.** A parameter nobody named is left out, so the
command keeps its own default for it.

**Layer the command line back on top.** This is what "never override" means when
you write it:

``` python
# what the user typed reaches the command exactly as the user typed it
filled = {key: value for key, value in filled.items() if key not in args}
bargs = {**bargs, **filled}
```

**A command's interface is its signature *and* its documentation.**

``` python
def declared_parameters(qx_command):
    return {arg.name for arg in qx_command.args} | \
           {option.name for option in qx_command.options}
```

For a Python command the signature is the whole story. For a MATLAB or Bash
command there is no Python signature at all — its parameters are documented ones.
Ask `gcs.declared_parameters`, not `qx_command.has_arg`, whenever the answer has
to hold for every class.

**Whether a dropped parameter is a mistake depends on the tier.** A batch file's
header and a recipe's global parameters state values for every command of a run,
so a value of theirs this command cannot take was meant for another one and is
dropped silently. A parameter written against the command itself is a mistake, and
`dropped` names it so you can say so.

**A run can refuse a batch tier outright.** `unset_batch_header_parameters` and
`unset_batch_session_parameters` are run level parameters — in
`gcs.extra_parameters`, so they never reach a command — that name what must not
be taken from the header and from a session's own entry. Each accepts a name, a
comma separated list, an array, a glob (`hcp_*`), `*` or `all`, and the
parameter given without a value unsets nothing; matching is `gcs.is_unset`,
`fnmatchcase` throughout. The helpers live in `general/batch_io.py`, re-exported
by `commands_support`, because the container launcher carries `batch_io` and
filters the header it reads the same way.

They exist because the header now reaches every command class, so a name two
commands share is a value they share: `targetfile` is declared by four commands
that write four different files.

Two implementation points worth knowing before you touch this:

* The header filter, `placement.without_unset`, runs **twice, around
  `check_deprecated_parameters`**, before anything reads the header: the
  folders and the log folder a header names place the run. `gmri` and
  `gmri log_folder` both call it. The names a header *states* and the names it
  *contributes* are not the same set — `_log: study` contributes `log` **and**
  `comlog_folders`, the second under a name nobody wrote — so filtering on both
  sides is what makes either spelling work. The remap is idempotent, so
  `merge_options` remapping again is a no-op.
* The per-session filter lives in `gcs.update_options`, which `gp.run` alone
  calls, so **only processing commands ever see that tier** and only they are
  affected by unsetting it.

**A recipe can say what a step is not to inherit**, in either of two spellings —
`unset_parameters`, taking a name, a comma separated list or an array, or the name
written with a leading `-` and no value. Both are read and removed by
`recipe._unset_names` before `select_parameters` runs, at step and at recipe level;
in `global_parameters` they raise. Neither can be an *absent* value: `''` is what
`img_suffix` and its kind default to and `None` is a value `export_hcp` documents,
so a recipe has to be able to state both.

**And one run-wide value is withheld without being asked**, because a recipe can
create the file its own parameter names. `recipe.PRODUCERS` maps a command to the
parameter naming what it writes and the run-wide parameter that names the same
file — `create_batch: (targetfile, batchfile)`, one row today. Before the first
step runs, `_withheld_by_production` decides from two facts nothing downstream can
know:

| exists at start | written by a step | what happens |
|---|---|---|
| no | yes, at step *N* | withheld from steps 1..*N*, noted in the runlog |
| no | no | the run does not start — but only if a step declares the parameter |
| yes | no | nothing; every step gets it |
| yes | yes, at step *N* | withheld from 1..*N* so a re-run matches a first run, with a warning |

Deciding from the state at the start rather than per step is what makes a recipe do
the same thing twice: a `batch.txt` left by an earlier run is otherwise
indistinguishable from the one this run just wrote. A `batchfile` written against a
step, or given on the command line, is passed through untouched and still raises
when the file is missing.

# The provenance report

Every run prints this before the command runs, and writes the same text to the
runlog and the comlog:

``` text
---> Parameters for hcp_pre_freesurfer

     parameter        source         value
     ---------------------------------------------------------------
     batchfile        command line   /study/processing/batch.txt
     hcp_brainsize    batch file     170
     hcp_t2           batch file     NONE
     overwrite        default        False
     sessionsfolder   studyfolder    /study/sessions
     studyfolder      command line   /study
```

``` python
banner = gcs.report_parameters(qx_command, options, sources)
```

It reports the parameters the command *declares*. A command that declares none
this run has a value for reports what was specified instead. Pass `session=` to
report the per-session tier, and only the keys that tier states are shown.

# The rules

**1. One parser, one entry point.** Read sessions with `gc.resolve_sessions()`.
Do not open a batch file yourself, in any language — that is how four parsers and
two filter dialects accumulated.

**2. `batch_io` and `folders` import nothing but the standard library.** Both
are spliced into `bin/qunex_container`, which runs on a login node with no QuNex
on the path, in one generated region: they must not import each other, and no
name may be defined in two of the modules and the launcher's own code.
`python/tests/test_batch_io.py` and `python/tests/test_container_drift.py`
enforce it.

**3. Rebuild the container after touching `batch_io.py` or `folders.py`.**

``` bash
qunex build_qx_container    # splices batch_io.py and folders.py into bin/qunex_container
```

Then commit the result, exactly as with `qx_commands.yaml`.
`python/tests/test_container_drift.py` fails if the copy drifts.

**4. Normalise a legacy spelling once, at the front door.**
`gcs.normalize_session_parameters` is that door. Adding a per-command exemption
puts you back where five conversions along one call chain did.

**5. The merge comes before the logging.** A batch file and a recipe file can
name a different study, and the run's log folder and logging settings are those
of the study they place it in. If you add a dispatch path, keep this order,
which is `gmri`'s:

1. `check_deprecated_parameters`, so everything below sees the names in use;
2. `placement.anchor`: what the command line names that is read before the
   study is known made absolute (`bio.anchor_command_line`), and for
   `run_recipe` the recipe file read once (`recipe.recipe_folders`);
3. `deduce_folders`, the first answer for the sessions folder `--sessions` are
   matched in. It follows the remap, so a deprecated `--basefolder` or
   `--subjectsfolder` counts as the sessions folder it is, and it turns
   `--studyfolder` into a sessions folder, because `resolve_sessions` globs the
   session ids in it when there is no batch file;
4. `resolve_sessions`, the header filtered by the unset patterns
   (`placement.without_unset`);
5. `merge_options`, both folders settled absolute;
6. `placement.hand_on_folders`, the settled folders handed to everything the
   command is called with;
7. `gf.resolve_sessions_folders`, the sessions' own folders against the merged
   sessions folder;
8. `placement.place_run`, which calls `gf.run_folders` with the tiers
   `[command line, recipe file, batch file header]`, still in the folder the run
   was started in: the study, whether it is known, `Placement.base` (the folder
   relative paths are taken from), the log folder, and the logging settings of
   that study;
9. `placement.work_in_study`: the warnings, then `placement.enter` into
   `Placement.base`;
10. `gl.set_active(placement.settings)`, and `RunContext(command, args,
    settings, name=..., logfolder=..., startfolder=...)`;
11. `run.logfolder` handed to a command that declares `logfolder`, the banner,
    and the dispatch.

`runCommand` is a wrapper that returns to the folder the run was started in
however `_run_command` ends. There is no second `deduce_folders`: the header
moves the study through `place_run`, which reads the tiers rather than the
merged options.

**6. Fill, never override.** A tier fills a parameter in. What is stated above it
always wins, and only stated values are filled at all.

**7. Ask the registry what a command takes.** `gcs.declared_parameters` for the
interface, `gcs.extra_parameters` for the run-level parameters that steer QuNex
rather than the command. `studyfolder` and `sessionsfolder` are among the
latter: a Python utility is handed one only if its signature takes it, a Bash
script only if its usage documents it — so a script that documents
`--studyfolder` has to parse it.

**8. Declare `batchfile` if the command should see the study's parameters.**
Either as a signature argument or as an option in the `.. qx_command:` block.

**9. Read the folders from `options`.** A processing command reads
`options["studyfolder"]` and `options["sessionsfolder"]` and never derives one
from the other — no `dirname(sessionsfolder)`, no `replace("sessions",
"subjects")`; `gf.subjects_folder` and `gf.processing_folder` give the rest. A
Python utility that takes `sessionsfolder` takes `studyfolder=None` too, last in
its signature so positional callers keep working, and resolves the pair with
`gf.sessions_folder(studyfolder, sessionsfolder)`.

**10. Write a session's folders relative to it.** In a session file or a batch
file, write a literal (`hcp: hcp`) or `gf.session_relative(path,
session_folder)`, never an `abspath`. Read one back through
`gc.resolve_sessions(..., sessionsfolder=...)`, or with
`gf.resolve_session_folders(record, session_folder)` when you read the file
yourself.

**11. A command runs in its study folder.** By the time a command is called,
`gmri` has entered `Placement.base` — the study the run knows, once it exists and
unless the command creates it — so a command resolves a relative path the user
gives against the current folder and nothing else. Do not `chdir`:
`placement.enter` is the one place that changes folder (and `gmri.runCommand`
the one that changes back), and `tests/test_relative_paths_runs.py` fails on any
other `os.chdir`. Make a path absolute before you change folder, write it into
a file (a scene, a symlink, a queued script) or hand it to a process that starts
elsewhere: `os.path.abspath` here is exactly the base the user meant. Use
`run.startfolder` for anything that must happen where the user started, as the
scheduler does for the folder a job starts in. A new entry point anchors what it
reads before the study is known (`bio.anchor_command_line`) and goes through
`runCommand`.

# Pitfalls

* **Filling `options` into a signature.** The converters recoded it. Use `stated`
  for anything called with parameters, `options` for a processing command that is
  handed the dictionary.
* **Asking `qx_command.has_arg` for a MATLAB or Bash command.** It answers for the
  Python signature, which those commands do not have, so it is `False` for every
  parameter they take. This is how bash scripts came to be called with no
  arguments at all.
* **Treating `--batchfile` as "run over these sessions".** It is where the header
  comes from as well. Ask whether the dispatcher can hand the command *one*
  session — whether it takes a `sourcefolder` or `folder` — not whether a batch
  file was given.
* **Deducing the study folder before the header is read.** The header can move it,
  and then the runlog lands in the wrong study for every run that names one.
  `deduce_folders` is an early answer, enough to find the sessions when there is
  no batch file; `place_run`, from the command line, the recipe file and the
  header, is the one that counts.
* **Joining a user path to the study yourself.** A relative path is meant from
  the study only when the run knows its study, and then `gmri` has already
  entered it. When the run names neither folder the user means the current
  folder, which `options["studyfolder"]` — the marked study, or the current
  folder's parent — is not. So `os.path.join(options["studyfolder"], path)` is
  redundant in the first case and wrong in the second: resolve against the
  current folder (rule 11).
* **Resolving a session's folders before the header is read.** For the same
  reason: the header can name the sessions folder they are relative to. Read the
  batch file with `resolve_folders=False`, and resolve them after the merge.
* **Taking a session's `hcp:` for an absolute path.** `read_batch` returns it as
  written, which in a study written now is relative to the session's folder.
  Resolve it first, as rule 10 says.
* **A second reader of the batch file.** Including in shell and in the container.
  The container gets a spliced copy of the one parser; nothing else needs one.
* **Matching with a regular expression.** Selection is glob matching everywhere.
  An unanchored regex made `--sessions=S10` select `S1`, `S100` and `xS10y`.
* **Reporting a value the command does not receive.** `report_parameters` is given
  `{**options, **stated}` for the classes called with parameters, so the banner
  and the call echo below it agree on how a value is spelled.

# Getting the most out of the tools

* **`gc.resolve_sessions()`** — sessions and header in one call, with the QuNex
  error types and the SLURM job-array split already handled.
* **`SessionList`** — `filter_by_key`, `filter_by_string`, `group_by_key`,
  `have_key`, `dont_have_key`, `get_list_by_key`. They return new `SessionList`s,
  so they chain. See [Developer utilities and classes](Developer-utilities).
* **`gcs.select_parameters(stated, sources, qx_command)`** — narrowing plus the
  list of what was left out, so you can warn about it.
* **`gcs.report_parameters(...)`** — the table, as a string. Print it and write it
  to the run context; do not build a second one.
* **`gcs.update_options(session, options, sources)`** — the `_key:` / `--key:`
  per-session overrides, applied and recorded. The only implementation of that
  mapping.
* **`gcs.declared_parameters(qx_command)`** — signature plus documented options,
  for every language.
* **`general/folders.py` (`gf`)** — the study layout in one place:
  `sessions_folder`, `study_folder`, `subjects_folder`, `processing_folder` and
  `find_study`, and for session files `session_relative`,
  `resolve_session_folders` and `resolve_sessions_folders`; and the rule that
  places a run, `run_folders`, with `study_exists` and `path_base`. It imports
  nothing from QuNex, so anything can use it. See [Developer utilities and
  classes](Developer-utilities).
* **`general/placement.py`** — how `gmri` anchors, places and enters a run:
  `anchor`, `hand_on_folders`, `place_run`, `work_in_study`, `enter`, and
  `for_jobs` for what a scheduled job is handed.
* **`gmri log_folder --command=<command> [<parameters>]`** — prints the folder a
  run with those parameters logs in; `bin/qunex.sh` asks it for the one command
  it runs itself.
* **`qunex list_sessions --batchfile=… --filter=…`** — prints the sessions a run
  would act on. The quickest way to check a selection before committing a job to
  it.
* **`python/tests/test_batch_io.py`** — the parser, the selection and the filter,
  and the assertion that the module stays a standard-library leaf.
* **`python/tests/test_gmri_dispatch.py`** — what each command class receives, and
  where. The place to add a case when you change the dispatch.
* **`python/tests/test_folders.py`** — the folder rule, the relative session
  folders, and where each of them is applied.
* **`python/tests/test_relative_paths.py` and `test_relative_paths_runs.py`** —
  which folder a relative path is taken from, for every kind of command, and the
  guard on `os.chdir`.
* **`python/tests/test_log_placement.py`** — where a run logs, and that the
  container launcher places every run where `gmri` does.

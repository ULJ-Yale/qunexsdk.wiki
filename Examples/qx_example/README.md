# qx_example — a worked QuNex extension

A complete, runnable QuNex extension, small enough to read in a few minutes. It is the
example carried through *The QuNex extensions whitepaper* in the QuNex SDK wiki, which
installs and runs every command in it and explains what each file is doing.

It contains one of everything:

| File | What it demonstrates |
|---|---|
| `python/qx_example_commands.py` | a Python **utility** command and a Python **processing** command |
| `python/qx_example_options.py` | declaring parameters and flags with `arglist` and `flaglist` |
| `python/qx_modules` | the file that makes an extension's Python code importable |
| `matlab/example_matlab_greet.m` | a MATLAB command, called with positional arguments |
| `bash/example_bash_greet.sh` | a bash script that is a QuNex command |
| `bin/example_helper.sh` | a plain script, on `PATH`, that is **not** a QuNex command |

## Installing it

```bash
# put it in a folder of your own that will hold extensions
mkdir -p $HOME/qunex_extensions
cp -r qx_example $HOME/qunex_extensions/

# the scripts have to be executable
chmod +x $HOME/qunex_extensions/qx_example/bin/*.sh
chmod +x $HOME/qunex_extensions/qx_example/bash/*.sh

# QUNEXEXTENSIONSFOLDERS names the folder *containing* qx_example
export QUNEXEXTENSIONSFOLDERS="$HOME/qunex_extensions"
source $TOOLS/$QUNEXREPO/env/qunex_environment.sh

# build the registry, so QuNex knows which commands the extension offers
qunex build_qx_registry
```

## Running it

```bash
qunex example_hello --example_name=QuNex --example_times=2

qunex example_greet_sessions \
    --sessions="s01,s02" \
    --sessionsfolder=/path/to/study/sessions \
    --example_greeting=Hi \
    --example_shout

qunex example_matlab_greet --name=QuNex --times=2

qunex example_bash_greet --example_name=QuNex

example_helper.sh    # not a QuNex command; on PATH under its own name
```

## Using it as a starting point

Copy the folder, rename it to `qx_<yourname>`, and work outwards from
`python/qx_example_commands.py`. Two things to remember as you do:

* **Rebuild the registry** (`qunex build_qx_registry`) after any change to a command's
  docstring — a new command, a rename, an edited `qx_command` block, or an edited
  `Parameters:` entry. The registry, not the source, is what QuNex reads.
* **Keep `python/qx_modules`.** Without it QuNex will not put your Python code on its
  path, and your commands will be listed and then fail to import.

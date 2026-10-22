# encoding: utf-8

"""
``qx_example_commands.py``

The python commands of the qx_example extension: one utility command and one
processing command. Neither is registered by any code here -- each is a
command because its docstring carries a `.. qx_command:` block, and
`qunex build_qx_registry` found it.

This module is deliberately not listed in `qx_modules`: QuNex imports it when
one of its commands is run.
"""

import qx_utilities.general.log as gl


def example_hello(example_name="world", example_times=1):
    """
    ``example_hello [--example_name=<name>] [--example_times=<n>]``

    Greets whoever is named -- the smallest useful command an extension can
    ship.

    ..  qx_command:
        type: utility

    Parameters:
        --example_name (str, default 'world'):
            Who to greet.

        --example_times (int, default 1):
            How many times to greet them.

    Returns:
        --greeting (str):
            The greeting, which is also printed.
    """

    greeting = "\n".join(["Hello, %s!" % example_name] * int(example_times))
    print(greeting)
    return greeting


def example_greet_sessions(sinfo, options, overwrite=False, thread=0):
    """
    ``example_greet_sessions [... processing options]``

    Greets every session in the batch file, once per session -- the shape of a
    processing command, with none of the processing.

    ..  qx_command:
        type: processing.session

    Parameters:
        --batchfile (str, default ''):
            The batch file listing the sessions to greet.

        --sessionsfolder (str, default '.'):
            The path to the study sessions folder.

        --example_greeting (str, default 'Hello'):
            The greeting to use.

        --example_shout (flag, default False):
            Greet in capitals.

    Returns:
        --log (SessionLog):
            The command's log, carrying its report and its status.
    """

    log = gl.SessionLog(sinfo, options, "Example greeting")

    greeting = "%s, %s!" % (options["example_greeting"], sinfo["id"])
    if options["example_shout"]:
        greeting = greeting.upper()

    log.step(greeting)

    return log.finish("session greeted")

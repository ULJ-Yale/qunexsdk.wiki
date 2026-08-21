# encoding: utf-8

"""
``qx_example_options.py``

The parameters the qx_example commands take, declared to QuNex.

A command's docstring says which parameters the command *accepts*. This file
says what a parameter *defaults to* and how its value is *read*, which is what
a processing command needs: it is handed the whole options dictionary, and a
parameter nobody declares here is missing from it unless the user names it.

This module is listed in `qx_modules`, so QuNex imports it on every call and
picks up the lists below.
"""


def is_set(value):
    """
    Reads a flag's value: the flag itself, or the usual spellings of yes.

    A converter is only a callable that takes what was written and returns
    what the command should see. `str`, `int` and `float` do for most
    parameters; this one is here because `--example_shout` can arrive either
    as a bare flag (True) or as a written value.
    """
    return value in (True, "yes", "true", "TRUE", "True", "1")


# The parameters, each as [name, default, converter]. Exactly three elements:
# QuNex reads defaults and applies converters for three-element entries only.
# A one-element entry is a heading, used to group the listing.
arglist = [
    ["# ---- qx_example settings"],
    ["example_name", "world", str],
    ["example_greeting", "Hello", str],
    ["example_times", 1, int],
    ["example_shout", False, is_set],
]


# The parameters that may be given without a value, each as
# [name, the value it sets] -- so `--example_shout` means
# `--example_shout=True`.
flaglist = [
    ["example_shout", True],
]

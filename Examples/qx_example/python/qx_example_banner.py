import pyfiglet                        # imported when the command is dispatched,
from termcolor import colored          # after QuNex has put the folder on the path


def example_banner(example_name="world"):
    """
    ``example_banner [--example_name=<name>]``

    Greets whoever is named in large letters, using packages the extension
    installs for itself.

    ..  qx_command:
        type: utility

    Parameters:
        --example_name (str, default 'world'):
            Who to greet.
    """

    print(colored(pyfiglet.figlet_format("Hello, %s!" % example_name), "cyan"))

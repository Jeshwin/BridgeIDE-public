"""BridgeIDE test suite.

Each test module (test_doorman.py, test_foundry.py, test_racketeer.py)
handles its own sys.path, environment variable, and module stub setup
to avoid import collisions between services that share module names
(e.g. both doorman/ and foundry/ have main.py and db/).
"""

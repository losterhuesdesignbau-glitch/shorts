"""Strict local test harness. Deny DNS, external connections and proxy use."""
import sys
import unittest
import os

def guard(event,args):
    if event in ('socket.getaddrinfo','socket.connect','socket.sendto'):
        host=args[0] if event=='socket.getaddrinfo' else args[1][0]
        if host!='127.0.0.1':
            raise AssertionError('Non-loopback traffic disabled in tests')

sys.addaudithook(guard)
os.environ.update(NO_PROXY='*',no_proxy='*')
suite=unittest.defaultTestLoader.discover('tests')
raise SystemExit(0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1)

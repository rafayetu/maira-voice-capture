import os

class Base(object):
    @property
    def is_test_env(self):
        return os.getenv("TEST_ENV") == "development"

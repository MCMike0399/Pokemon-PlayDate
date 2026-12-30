"""Journey drivers talk to the checksummed client through this adapter.

ready, send, recover, quiesce, and close keep the client's arguments and
results. read delegates to Client.read, which checks the digest and identity,
and refuses a missing or non-object reply.
"""

from tools.harness.protocol import ProtocolError


class JourneyClient:
    def __init__(self, client):
        self.client = client

    def ready(self, timeout=15):
        return self.client.ready(timeout=timeout)

    def send(self, commands, timeout=60, max_frames=1800):
        return self.client.send(commands, timeout=timeout, max_frames=max_frames)

    def recover(self, timeout=5):
        return self.client.recover(timeout=timeout)

    def quiesce(self):
        return self.client.quiesce()

    def close(self):
        return self.client.close()

    def read(self, filename):
        parsed = self.client.read(filename)
        if not isinstance(parsed, dict):
            raise ProtocolError(f"checked read requires an object: {filename}")
        return parsed

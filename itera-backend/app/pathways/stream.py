"""In-process fan-out of build events to the clients watching a pathway."""
import asyncio


class BuildBroadcaster:
    def __init__(self):
        self._queues: dict[str, list[asyncio.Queue]] = {}

    def open(self, pid: str) -> None:
        self._queues.setdefault(pid, [])

    def active(self, pid: str) -> bool:
        return pid in self._queues

    def subscribe(self, pid: str) -> asyncio.Queue:
        """Live events for a build; None marks the end, at once if nothing is building."""
        queue: asyncio.Queue = asyncio.Queue()
        if pid in self._queues:
            self._queues[pid].append(queue)
        else:
            queue.put_nowait(None)
        return queue

    def unsubscribe(self, pid: str, queue: asyncio.Queue) -> None:
        if queue in self._queues.get(pid, []):
            self._queues[pid].remove(queue)

    def publish(self, pid: str, event: dict) -> None:
        for queue in self._queues.get(pid, []):
            queue.put_nowait(event)

    def close(self, pid: str) -> None:
        for queue in self._queues.pop(pid, []):
            queue.put_nowait(None)


broadcaster = BuildBroadcaster()

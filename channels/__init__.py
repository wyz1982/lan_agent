from abc import ABC, abstractmethod


class ChannelBase(ABC):
    name = "base_channel"
    description = "Base channel"

    @abstractmethod
    def start(self):
        pass

    @abstractmethod
    def stop(self):
        pass


__all__ = ["ChannelBase"]

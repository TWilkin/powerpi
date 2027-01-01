from abc import ABC, abstractmethod
from asyncio import Lock, get_event_loop, timeout
from dataclasses import dataclass

from zigpy.device import Device as ZigPyDevice
from zigpy.types import EUI64
from zigpy.zcl.clusters import Cluster
from zigpy.zcl.foundation import (
    Attribute,
    DataClass,
    DataType,
    GeneralCommand,
    Status,
    ZCLAttributeDef,
    ZCLHeader
)
from zigpy.zcl.helpers import ReportingConfig

from zigbee_controller.zigbee import (
    ClusterGeneralCommandListener,
    DeviceJoinListener,
    HandleMessageListener
)


@dataclass
class AttributeReport:
    attribute_reports: list[Attribute]


class ZigbeeReportMixin(ABC):
    '''
    Mixin to be used to bind to a cluster to listen for reports on a schedule.
    Expected to be used alongside ZigbeeMixin.
    '''

    @abstractmethod
    def on_report(self, cluster: Cluster, attribute: Attribute):
        '''
        Override this method to listen to the attribute values registered in the reports.
        '''

    async def _register_reports(self, cluster: Cluster, attributes: list[str], frequency: int):
        '''
        Register for reports for the specified cluster attributes at the specified frequency.
        '''
        if len(attributes) == 0:
            return

        max_interval = min(frequency, 0xFFFE)
        min_interval = min(max_interval, 60 * 60)

        registered = False
        lock = Lock()
        join_listener: DeviceJoinListener | None
        message_listener: HandleMessageListener | None

        async def register():
            nonlocal registered
            try:
                await cluster.bind()

                reports: dict[ZCLAttributeDef, ReportingConfig] = {}
                for attribute in attributes:
                    attribute_def = getattr(
                        cluster.AttributeDefs, attribute
                    )

                    data_type = DataType.from_type_id(
                        attribute_def.zcl_type
                    ).type_class
                    reportable_change = 1 if data_type == DataClass.Analog else None

                    reports[attribute_def] = ReportingConfig(
                        min_interval,
                        max_interval,
                        reportable_change
                    )

                result = await cluster.configure_reporting_multiple(reports)

                failed = [
                    record for record in result
                    if record.status != Status.SUCCESS
                ]
                if not result or failed:
                    self.log_warning(
                        'Registered %d of %d report(s), will try again when it reappears: %s',
                        len(reports) - len(failed),
                        len(reports),
                        [
                            (record.attrid, record.status)
                            for record in failed
                        ]
                    )
                    return

                self.log_info('Registered %d report(s)', len(reports))

                registered = True

                if join_listener is not None:
                    self._zigbee_controller.remove_listener(join_listener)

                if message_listener is not None:
                    self._zigbee_controller.remove_listener(
                        message_listener
                    )

                return
            except TimeoutError:
                self.log_warning(
                    'Registering report(s) failed, likely the device is not on, will try again when it reappears'
                )
            except Exception as ex:
                self.log_error(ex)
                raise

        async def register_once(reappear: bool):
            async with lock:
                if reappear:
                    self.log_info('Device appeared, re-attempting bind')

                if registered:
                    return

                async with timeout(10):
                    await register()

        def on_device_appear(device: ZigPyDevice):
            nonlocal registered

            ieee = EUI64(device.ieee)

            if not registered and ieee == self.ieee and device.nwk == self.nwk:
                # this is the current device, so we can call register again
                loop = get_event_loop()
                loop.run_until_complete(register_once(True))

        join_listener = DeviceJoinListener(on_device_appear)
        message_listener = HandleMessageListener(on_device_appear)

        self._zigbee_controller.add_listener(join_listener)
        self._zigbee_controller.add_listener(message_listener)

        self.__add_report_listener(cluster)

        await register_once(False)

    def __add_report_listener(self, cluster: Cluster):
        def on_report(frame: ZCLHeader, report: AttributeReport):
            if frame.command_id != GeneralCommand.Report_Attributes:
                return

            for attribute in report.attribute_reports:
                self.on_report(cluster, attribute)

        cluster.add_listener(
            ClusterGeneralCommandListener(on_report)
        )

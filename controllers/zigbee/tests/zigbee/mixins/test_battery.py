from asyncio import Future
from unittest.mock import MagicMock, PropertyMock

import pytest
from powerpi_common.logger import Logger, LogMixin
from powerpi_common.mqtt import MQTTClient
from powerpi_common.sensor import Sensor
from powerpi_common_test.device.mixin import InitialisableMixinTestBase
from pytest_mock import MockerFixture
from zigpy.device import Device as ZigPyDevice
from zigpy.zcl.clusters.general import PowerConfiguration
from zigpy.zcl.clusters import Cluster
from zigpy.zcl.foundation import DataType, Status, TypeValue

from zigbee_controller.zigbee import ZigbeeController
from zigbee_controller.zigbee.mixins import ZigbeeBatteryMixin


class ExampleSensor(Sensor, ZigbeeBatteryMixin, LogMixin):
    def __init__(
        self,
        logger: Logger,
        mqtt_client: MQTTClient,
        zigbee_controller: ZigbeeController,
        device: ZigPyDevice
    ):
        Sensor.__init__(
            self,
            logger,
            mqtt_client,
            name='test'
        )
        ZigbeeBatteryMixin.__init__(self)
        self._logger = logger
        self._zigbee_controller = zigbee_controller
        self.__device = device

    @property
    def _zigbee_device(self):
        return self.__device

    async def deinitialise(self):
        pass


class TestBatteryMixin(InitialisableMixinTestBase):
    @pytest.mark.parametrize(
        'cluster_id,value,computed_value,expected',
        [
            (0x1000, 46, 0, False),  # wrong cluster
            (PowerConfiguration.cluster_id, 46, 23, True),  # correct cluster
            (PowerConfiguration.cluster_id, 0, 0, True),  # min value
            (PowerConfiguration.cluster_id, 200, 100, True),  # max value
            (PowerConfiguration.cluster_id, 0xFF, 0, False)  # invalid value
        ]
    )
    def test_on_report(
        self,
        subject: ExampleSensor,
        powerpi_mqtt_producer: MagicMock,
        cluster: Cluster,
        mocker: MockerFixture,
        cluster_id: int,
        value: int,
        computed_value: int,
        expected: bool
    ):
        type(cluster).cluster_id = PropertyMock(return_value=cluster_id)

        attribute = mocker.MagicMock()
        type(attribute).attrid = PropertyMock(return_value=0x01)
        type(attribute).value = PropertyMock(
            return_value=TypeValue(None, value)
        )

        subject.on_report(cluster, attribute)

        if expected:
            topic = 'event/test/battery'
            message = {'value': computed_value, 'unit': '%'}

            powerpi_mqtt_producer.assert_called_once()
            powerpi_mqtt_producer.assert_called_once_with(topic, message)
        else:
            powerpi_mqtt_producer.assert_not_called()

    @pytest.fixture
    def subject(
        self,
        powerpi_logger,
        powerpi_mqtt_client,
        zigbee_controller,
        zigbee_device
    ):
        return ExampleSensor(
            powerpi_logger,
            powerpi_mqtt_client,
            zigbee_controller,
            zigbee_device
        )

    @pytest.fixture(autouse=True)
    def cluster(self, zigbee_in_cluster: Cluster,  mocker: MockerFixture):
        future = Future()
        future.set_result(True)
        zigbee_in_cluster.bind.return_value = future

        record = mocker.MagicMock()
        type(record).status = PropertyMock(return_value=Status.SUCCESS)
        response = mocker.MagicMock()
        type(response).status_records = PropertyMock(return_value=[record])
        future = Future()
        future.set_result(response)
        zigbee_in_cluster.configure_reporting_multiple.return_value = future

        zigbee_in_cluster.AttributeDefs.battery_percentage_remaining.zcl_type \
            = DataType.from_python_type(int).type_id

        return zigbee_in_cluster

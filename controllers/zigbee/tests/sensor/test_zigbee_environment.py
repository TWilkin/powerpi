from asyncio import Future
from dataclasses import dataclass
from unittest.mock import MagicMock, PropertyMock

from powerpi_common_test.device.mixin import InitialisableMixinTestBase
from powerpi_common_test.sensor import SensorTestBase
import pytest
from pytest_mock import MockerFixture
from zigpy.zcl.clusters import Cluster
from zigpy.zcl.foundation import DataType, Status, TypeValue

from zigbee_controller.sensor.zigbee_environment import ZigbeeEnvironmentSensor


@dataclass
class Attribute:
    id: int


class TestZigbeeEnvironmentSensor(SensorTestBase, InitialisableMixinTestBase):
    @pytest.mark.parametrize('cluster_id,attribute_id,action,unit,value,computed_value,expected', [
        (0x0405, 10, 'humidity', '%', 1234, 12.34, True),  # correct humidity
        (0x0402, 10, 'temperature', '°C', 4321,
         43.21, True),  # correct temperature
        (0x0001, 20, 'battery', '%', 123, 61.5, True),  # correct battery
        (0x0405, 10, 'humidity', '%', 0xFFFF, 0, False),  # invalid humidity
        (0x0402, 10, 'temperature', '°C', 0x8000, 0, False),  # invalid temperature
        (40, 10, '', '', 123, 0, False),  # invalid cluster
        (10, 40, '', '', 123, 0, False)  # invalid attribute
    ])
    def test_on_report(
        self,
        subject: ZigbeeEnvironmentSensor,
        powerpi_mqtt_producer: MagicMock,
        cluster: Cluster,
        mocker: MockerFixture,
        cluster_id: int,
        attribute_id: int,
        action: str,
        unit: str,
        value: int,
        computed_value: float,
        expected: bool
    ):
        type(cluster).cluster_id = PropertyMock(return_value=cluster_id)

        attribute = mocker.MagicMock()
        type(attribute).attrid = PropertyMock(return_value=attribute_id)
        type(attribute).value = PropertyMock(
            return_value=TypeValue(None, value)
        )

        subject.on_report(cluster, attribute)

        if expected:
            self.__verify_publish(
                powerpi_mqtt_producer, action, computed_value, unit
            )
        else:
            powerpi_mqtt_producer.assert_not_called()

    @pytest.fixture
    def subject(self,  powerpi_logger, powerpi_mqtt_client, zigbee_controller):
        return ZigbeeEnvironmentSensor(
            logger=powerpi_logger,
            mqtt_client=powerpi_mqtt_client,
            zigbee_controller=zigbee_controller,
            metrics={'humidity': 'visible', 'temperature': 'read'},
            ieee='00:00:00:00:00:00:00:00',
            nwk='0xAAAA',
            name='test'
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

        type(zigbee_in_cluster).attributes_by_name = PropertyMock(return_value={
            'measured_value': Attribute(10),
            'battery_percentage_remaining': Attribute(20),
        })

        zigbee_in_cluster.AttributeDefs.battery_percentage_remaining.zcl_type \
            = DataType.from_python_type(int).type_id
        zigbee_in_cluster.AttributeDefs.measured_value.zcl_type \
            = DataType.from_python_type(int).type_id

        return zigbee_in_cluster

    def __verify_publish(
        self,
        powerpi_mqtt_producer: MagicMock,
        action: str,
        value: int,
        unit: str
    ):
        topic = f'event/test/{action}'

        message = {'value': value, 'unit': unit}

        powerpi_mqtt_producer.assert_called_once()
        powerpi_mqtt_producer.assert_called_once_with(topic, message)

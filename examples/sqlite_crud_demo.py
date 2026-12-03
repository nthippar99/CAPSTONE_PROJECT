from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

from sqlalchemy import String, Uuid, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


class DemoBase(DeclarativeBase):
    pass


class DemoDevice(DemoBase):
    __tablename__ = "devices"

    device_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    device_type: Mapped[str] = mapped_column(String, nullable=False)
    ip_address: Mapped[str] = mapped_column(String(15), nullable=False)
    status: Mapped[str] = mapped_column(String(7), nullable=False)


def main() -> None:
    device_id = uuid4()

    with TemporaryDirectory(prefix="netpulse-crud-demo-") as temporary_directory:
        database_path = Path(temporary_directory) / "demo.db"
        engine = create_engine(
            f"sqlite:///{database_path}",
            connect_args={"check_same_thread": False},
        )
        DemoBase.metadata.create_all(bind=engine)
        session_factory = sessionmaker(
            bind=engine, autoflush=False, expire_on_commit=False
        )

        with session_factory.begin() as session:
            session.add(
                DemoDevice(
                    device_id=device_id,
                    name="CRUD Demo Router",
                    device_type="router",
                    ip_address="192.0.2.10",
                    status="online",
                )
            )
        print(f"Create: inserted sample device {device_id}.")

        with session_factory() as session:
            device = session.scalar(
                select(DemoDevice).where(DemoDevice.device_id == device_id)
            )
            assert device is not None
            print(f"Read: found {device.name} with status {device.status}.")

        with session_factory.begin() as session:
            device = session.scalar(
                select(DemoDevice).where(DemoDevice.device_id == device_id)
            )
            assert device is not None
            device.status = "offline"
        print("Update: changed the sample device status to offline.")

        with session_factory.begin() as session:
            device = session.scalar(
                select(DemoDevice).where(DemoDevice.device_id == device_id)
            )
            assert device is not None
            session.delete(device)

        with session_factory() as session:
            assert session.scalar(
                select(DemoDevice).where(DemoDevice.device_id == device_id)
            ) is None
        print("Delete: session.delete() removed the sample device.")

        engine.dispose()

    print("The demo used a temporary SQLite database; netpulse.db was not changed.")


if __name__ == "__main__":
    main()
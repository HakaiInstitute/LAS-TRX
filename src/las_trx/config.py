import enum
import os
from datetime import date

from csrsrs import CSRSTransformer
from csrsrs.enums import CoordType, Reference, VerticalDatum
from csrsrs.utils import date_to_decimal_year
from pydantic import BaseModel
from pyproj.crs import (
    CRS,
    CompoundCRS,
    GeocentricCRS,
    GeographicCRS,
    ProjectedCRS,
    VerticalCRS,
)
from pyproj.crs.coordinate_operation import UTMConversion
from pyproj.crs.coordinate_system import Cartesian2DCS


class TrxVd(str, enum.Enum):  # noqa: UP042 - StrEnum would change str() output
    WGS84 = "WGS84"
    GRS80 = "GRS80"
    CGG2013A = "CGVD2013/CGG2013a"
    CGG2013 = "CGVD2013/CGG2013"
    HT2_2010v70 = "CGVD28/HT2_2010v70"

    @property
    def vertical_crs(self) -> VerticalCRS | None:
        if self == TrxVd.CGG2013:
            return VerticalCRS.from_epsg(6647)
        elif self == TrxVd.CGG2013A:
            return VerticalCRS.from_dict({
                "$schema": "https://proj.org/schemas/v0.7/projjson.schema.json",
                "type": "VerticalCRS",
                "name": "CGVD2013(CGG2013a) height",
                "datum": {
                    "type": "VerticalReferenceFrame",
                    "name": "Canadian Geodetic Vertical Datum of 2013 (CGG2013a)",
                },
                "coordinate_system": {
                    "subtype": "vertical",
                    "axis": [
                        {
                            "name": "Gravity-related height",
                            "abbreviation": "H",
                            "direction": "up",
                            "unit": "metre",
                        }
                    ],
                },
                "scope": "Geodesy, engineering survey, topographic mapping.",
                "area": (
                    "Canada - onshore and offshore - Alberta; British Columbia; Manitoba; New Brunswick; "
                    "Newfoundland and Labrador; Northwest Territories; Nova Scotia; Nunavut; Ontario; "
                    "Prince Edward Island; Quebec; Saskatchewan; Yukon."
                ),
                "bbox": {
                    "south_latitude": 38.21,
                    "west_longitude": -141.01,
                    "north_latitude": 86.46,
                    "east_longitude": -40.73,
                },
            })
        elif self == TrxVd.HT2_2010v70:
            return VerticalCRS.from_epsg(5713)
        return None

    def to_csrsrs(self) -> VerticalDatum:
        return VerticalDatum[self.name]


class TrxReference(str, enum.Enum):  # noqa: UP042 - StrEnum would change str() output
    NAD83CSRS = "NAD83(CSRS)"
    WGS84 = "WGS84"
    ITRF20 = "ITRF2020"
    ITRF14 = "ITRF2014"
    ITRF08 = "ITRF2008"
    ITRF05 = "ITRF2005"
    ITRF00 = "ITRF2000"
    ITRF97 = "ITRF97"
    ITRF96 = "ITRF96"
    ITRF94 = "ITRF94"
    ITRF93 = "ITRF93"
    ITRF92 = "ITRF92"
    ITRF91 = "ITRF91"
    ITRF90 = "ITRF90"
    ITRF89 = "ITRF89"
    ITRF88 = "ITRF88"

    @property
    def geodetic_crs(self) -> GeographicCRS:
        if self == TrxReference.NAD83CSRS:
            return GeographicCRS.from_epsg(4617)
        elif self == TrxReference.ITRF20:
            return GeographicCRS.from_epsg(9989)
        elif self == TrxReference.ITRF14:
            return GeographicCRS.from_epsg(9000)
        elif self == TrxReference.ITRF08:
            return GeographicCRS.from_epsg(8999)
        elif self == TrxReference.ITRF05:
            return GeographicCRS.from_epsg(8998)
        elif self == TrxReference.ITRF00:
            return GeographicCRS.from_epsg(8997)
        elif self == TrxReference.ITRF97:
            return GeographicCRS.from_epsg(8996)
        elif self == TrxReference.ITRF96:
            return GeographicCRS.from_epsg(8995)
        elif self == TrxReference.ITRF94:
            return GeographicCRS.from_epsg(8994)
        elif self == TrxReference.ITRF93:
            return GeographicCRS.from_epsg(8993)
        elif self == TrxReference.ITRF92:
            return GeographicCRS.from_epsg(8992)
        elif self == TrxReference.ITRF91:
            return GeographicCRS.from_epsg(8991)
        elif self == TrxReference.ITRF90:
            return GeographicCRS.from_epsg(8990)
        elif self == TrxReference.ITRF89:
            return GeographicCRS.from_epsg(8989)
        elif self == TrxReference.ITRF88:
            return GeographicCRS.from_epsg(8988)
        elif self == TrxReference.WGS84:
            return GeographicCRS.from_epsg(4326)
        else:
            raise KeyError(f"No implementation found for {self}")

    @property
    def vertical_datums(self) -> tuple["TrxVd", ...]:
        """Vertical datums that csrsrs can transform to or from in this reference frame."""
        if self == TrxReference.NAD83CSRS:
            return (TrxVd.GRS80, TrxVd.CGG2013A, TrxVd.CGG2013, TrxVd.HT2_2010v70)
        if self == TrxReference.WGS84:
            return (TrxVd.WGS84,)
        return (TrxVd.GRS80,)

    def to_csrsrs(self) -> Reference:
        return Reference[self.name]


class TrxCoordType(str, enum.Enum):  # noqa: UP042 - StrEnum would change str() output
    CART = "Cartesian"
    GEOG = "Geographic"
    UTM3 = "UTM3"
    UTM4 = "UTM4"
    UTM5 = "UTM5"
    UTM6 = "UTM6"
    UTM7 = "UTM7"
    UTM8 = "UTM8"
    UTM9 = "UTM9"
    UTM10 = "UTM10"
    UTM11 = "UTM11"
    UTM12 = "UTM12"
    UTM13 = "UTM13"
    UTM14 = "UTM14"
    UTM15 = "UTM15"
    UTM16 = "UTM16"
    UTM17 = "UTM17"
    UTM18 = "UTM18"
    UTM19 = "UTM19"
    UTM20 = "UTM20"
    UTM21 = "UTM21"
    UTM22 = "UTM22"
    UTM23 = "UTM23"

    def is_utm(self) -> bool:
        return self.value[:3] == "UTM"

    @property
    def utm_zone(self) -> int:
        if not self.is_utm():
            raise ValueError(f"{self} is not an UTM type")
        return int(self.value[3:])

    @classmethod
    def from_utm_zone(cls, zone: int) -> "TrxCoordType":
        if zone < 3 or zone > 23:
            raise ValueError(f"Unsupported UTM zone {zone}")
        return cls(f"UTM{zone}")

    def to_csrsrs(self) -> CoordType:
        return CoordType[self.name]


class ReferenceConfig(BaseModel):
    ref_frame: TrxReference
    epoch: date
    vd: TrxVd
    coord_type: TrxCoordType

    @property
    def crs(self) -> CRS:
        geodetic_crs = self.ref_frame.geodetic_crs

        # See compound CRS docs https://pyproj4.github.io/pyproj/stable/build_crs.html
        if self.coord_type == TrxCoordType.CART:
            xy_crs = GeocentricCRS(name=geodetic_crs.name, datum=geodetic_crs.datum)
        elif self.coord_type == TrxCoordType.GEOG:
            xy_crs = geodetic_crs
        elif self.coord_type.is_utm():
            xy_crs = ProjectedCRS(
                name=f"{geodetic_crs.name} / UTM zone {self.coord_type.utm_zone}N",
                conversion=UTMConversion(str(self.coord_type.utm_zone), hemisphere="N"),
                geodetic_crs=geodetic_crs,
                cartesian_cs=Cartesian2DCS(),
            )
        else:
            raise IndexError(f"Could not create horizontal CRS for {self.coord_type}")

        z_crs = self.vd.vertical_crs

        if z_crs is not None and not xy_crs.is_geocentric:
            return CompoundCRS(name=f"{xy_crs.name} + {z_crs.name}", components=[xy_crs, z_crs])
        elif xy_crs.is_geographic:
            return xy_crs.to_3d()

        return xy_crs


class TransformConfig(BaseModel):
    origin: ReferenceConfig
    destination: ReferenceConfig
    max_workers: int = os.cpu_count()

    def build_transformer(self) -> CSRSTransformer:
        """Build the csrsrs transformer that converts origin coordinates to destination coordinates."""
        o, d = self.origin, self.destination
        return CSRSTransformer(
            s_ref_frame=o.ref_frame.to_csrsrs(),
            s_epoch=date_to_decimal_year(o.epoch),
            s_vd=o.vd.to_csrsrs(),
            s_coords=o.coord_type.to_csrsrs(),
            t_ref_frame=d.ref_frame.to_csrsrs(),
            t_epoch=date_to_decimal_year(d.epoch),
            t_vd=d.vd.to_csrsrs(),
            t_coords=d.coord_type.to_csrsrs(),
        )

from collections import OrderedDict

from ..core import data_utils as obj


# Returns the HVAC distribution system based on the specified type
# "air"
# "hydronic"
# Distribution System Efficiency (DSE) is NOT SUPPORTED (no h2k representation)
# This function must run after heating/cooling/heat pump systems are built
def get_hvac_distribution(h2k_dict, model_data):
    heating_dist_type = model_data.get_heating_distribution_type()
    ac_hp_dist_type = model_data.get_ac_hp_distribution_type()
    supplemental_heating_dist_types = model_data.get_suppl_heating_distribution_types()  # A list
    model_data.get_system_id("primary_heating")
    model_data.get_system_id("air_conditioning")
    model_data.get_system_id("air_heat_pump")
    model_data.get_system_id("ground_heat_pump")
    model_data.get_system_id("water_heat_pump")

    # TODO: Better handle determination of which floor areas to include here (total area assumed)
    ag_heated_floor_area = model_data.get_building_detail("ag_heated_floor_area")
    bg_heated_floor_area = model_data.get_building_detail("bg_heated_floor_area")
    cfa_served = ag_heated_floor_area + bg_heated_floor_area

    hvac_dist_systems = []

    # We have already "activated" distribution system types with the model_data.set_xx_distribution_type() method
    # We combine them here and loop through them, removing duplicates such that if two systems call for the same
    # type of distribution they will use the same one.
    # This behaviour is supported by the pre-defined distribution system ids set up at the beginning of the get_systems() function
    # Dedicated extra distributions (2nd+ HeatingSystem on air/hydronic) are appended after — see allocate_* helpers.
    for hvac_dist_type in list(
        OrderedDict.fromkeys([heating_dist_type, ac_hp_dist_type, *supplemental_heating_dist_types])
    ):
        if "air_" in str(hvac_dist_type):
            hvac_dist_systems = [
                *hvac_dist_systems,
                _build_air_distribution(
                    model_data,
                    model_data.get_system_id("hvac_air_distribution"),
                    hvac_dist_type,
                    cfa_served,
                ),
            ]

        elif "hydronic_" in str(hvac_dist_type):
            # HydronicDistributionType choices are “radiator”, “baseboard”, “radiant floor”, “radiant ceiling”, or “water loop”.
            # However, h2k does not include sufficient information to determine which is used, so we default to "radiator" (without radiant floor explicitly defined)

            [base_type, sub_type] = hvac_dist_type.split("_")

            # If the file has radiant heating specified then use that instead of the default sub_type ("radiator")
            radiant_type = get_radiant_heating_type(h2k_dict, model_data)

            hvac_dist_systems = [
                *hvac_dist_systems,
                _build_hydronic_distribution(
                    model_data.get_system_id("hvac_hydronic_distribution"),
                    radiant_type if radiant_type is not None else sub_type,
                    cfa_served,
                ),
            ]

    # Extra distributions allocated when multiple HeatingSystems would otherwise share one HVACDistribution
    for extra_dist in model_data.get_extra_hvac_distributions():
        if "air_" in extra_dist["type"]:
            hvac_dist_systems = [
                *hvac_dist_systems,
                _build_air_distribution(model_data, extra_dist["id"], extra_dist["type"], cfa_served),
            ]
        elif "hydronic_" in extra_dist["type"]:
            [base_type, sub_type] = extra_dist["type"].split("_")
            radiant_type = get_radiant_heating_type(h2k_dict, model_data)
            hvac_dist_systems = [
                *hvac_dist_systems,
                _build_hydronic_distribution(
                    extra_dist["id"],
                    radiant_type if radiant_type is not None else sub_type,
                    cfa_served,
                ),
            ]

    return hvac_dist_systems


def _build_air_distribution(model_data, dist_id, hvac_dist_type, cfa_served):
    # “regular velocity”, “gravity”, or “fan coil” are the supported types
    # Not all of these are defined in h2k
    [base_type, sub_type] = hvac_dist_type.split("_")
    # Currently only handling regular velocity with default duct inputs
    return {
        "SystemIdentifier": {"@id": dist_id},
        "DistributionSystemType": {
            "AirDistribution": {
                "AirDistributionType": sub_type,
                "DuctLeakageMeasurement": [
                    {
                        "DuctType": "supply",
                        "DuctLeakage": {
                            "Units": "CFM25",
                            "Value": 0,
                            "TotalOrToOutside": "to outside",
                        },
                    },
                    {
                        "DuctType": "return",
                        "DuctLeakage": {
                            "Units": "CFM25",
                            "Value": 0,
                            "TotalOrToOutside": "to outside",
                        },
                    },
                ],
                "Ducts": [
                    {
                        "SystemIdentifier": {"@id": model_data.next_duct_id()},
                        "DuctType": "supply",
                        "DuctInsulationRValue": 0.0,
                    },
                    {
                        "SystemIdentifier": {"@id": model_data.next_duct_id()},
                        "DuctType": "return",
                        "DuctInsulationRValue": 0.0,
                    },
                ],
            }
        },
        "ConditionedFloorAreaServed": cfa_served,
    }


def _build_hydronic_distribution(dist_id, hydronic_type, cfa_served):
    return {
        "SystemIdentifier": {"@id": dist_id},
        "DistributionSystemType": {
            "HydronicDistribution": {
                "HydronicDistributionType": hydronic_type,
            }
        },
        "ConditionedFloorAreaServed": cfa_served,
    }


radiant_map = [
    {"AtticCeiling": "radiant ceiling"},
    {"FlatRoof": "radiant ceiling"},
    {"AboveCrawlspace": "radiant floor"},
    {"SlabOnGrade": "radiant floor"},
    {"AboveBasement": "radiant floor"},
    {"Basement": "radiant floor"},
]


def get_radiant_heating_type(h2k_dict, model_data):
    if "RadiantHeating" not in obj.get_val(h2k_dict, "HouseFile,House,HeatingCooling").keys():
        return None

    radiant_heating = obj.get_val(h2k_dict, "HouseFile,House,HeatingCooling,RadiantHeating")

    fraction_area_list = []
    for location in radiant_map:
        fraction_area_list = [
            *fraction_area_list,
            float(radiant_heating[list(location.keys())[0]]["@fractionOfArea"]),
        ]

    largest_type_index = fraction_area_list.index(max(fraction_area_list))

    radiant_type = list(radiant_map[largest_type_index].values())[0]

    return radiant_type

import json
from pathlib import Path
import random
import pytest

from proxy_studio.services.profile_rotation import (
    filter_profiles,
    choose_profile,
    rotate_node_profile,
    apply_profile,
    load_catalog,
)


@pytest.fixture
def mock_catalog_data():
    return {
        "profiles": [
            {
                "id": "id-jak-udp",
                "country_code": "ID",
                "country": "Indonesia",
                "city_code": "jak",
                "remote": "remote id-jak.prod.surfshark.com 1194",
                "is_virtual": False,
                "tags": ["p2p"],
            },
            {
                "id": "sg-sng-udp",
                "country_code": "SG",
                "country": "Singapore",
                "city_code": "sng",
                "remote": "remote sg-sng.prod.surfshark.com 1194",
                "is_virtual": False,
                "tags": ["p2p"],
            },
            {
                "id": "al-tia-udp",
                "country_code": "AL",
                "country": "Albania",
                "city_code": "tia",
                "remote": "remote al-tia.prod.surfshark.com 1194",
                "is_virtual": True,
                "tags": ["virtual", "p2p"],
            },
            {
                "id": "vn-hcm-udp",
                "country_code": "VN",
                "country": "Vietnam",
                "city_code": "hcm",
                "remote": "remote vn-hcm.prod.surfshark.com 1194",
                "is_virtual": True,
                "tags": ["virtual", "p2p"],
            },
        ]
    }


@pytest.fixture
def setup_mock_catalog(tmp_path, mock_catalog_data):
    configs_dir = tmp_path / "configs"
    configs_dir.mkdir(parents=True, exist_ok=True)
    surf_dir = configs_dir / "surfshark"
    surf_dir.mkdir(parents=True, exist_ok=True)

    # create sample template
    (surf_dir / "node-01.ovpn").write_text("client\ndev tun\nremote sample.com 1194\n")
    (configs_dir / "surfshark-locations.json").write_text(json.dumps(mock_catalog_data))
    return tmp_path


def test_filter_profiles(mock_catalog_data):
    profiles = mock_catalog_data["profiles"]

    # filter server_type physical
    physical = filter_profiles(profiles, server_type="physical")
    assert len(physical) == 2
    assert all(not p["is_virtual"] for p in physical)

    # filter server_type virtual
    virtual = filter_profiles(profiles, server_type="virtual")
    assert len(virtual) == 2
    assert all(p["is_virtual"] for p in virtual)

    # filter server_type any
    any_profiles = filter_profiles(profiles, server_type="any")
    assert len(any_profiles) == 4

    # filter country
    id_profiles = filter_profiles(profiles, country="ID")
    assert len(id_profiles) == 1
    assert id_profiles[0]["id"] == "id-jak-udp"

    # filter country + server_type
    vn_virtual = filter_profiles(profiles, country="VN", server_type="virtual")
    assert len(vn_virtual) == 1
    assert vn_virtual[0]["id"] == "vn-hcm-udp"

    vn_physical = filter_profiles(profiles, country="VN", server_type="physical")
    assert len(vn_physical) == 0

    # exclude_ids
    excluded = filter_profiles(profiles, exclude_ids={"id-jak-udp", "sg-sng-udp"})
    assert len(excluded) == 2
    assert set(p["id"] for p in excluded) == {"al-tia-udp", "vn-hcm-udp"}


def test_choose_profile_server_type(setup_mock_catalog):
    root = setup_mock_catalog
    rng = random.Random(42)

    for _ in range(20):
        p_phys = choose_profile(server_type="physical", root=root, rng=rng)
        assert p_phys is not None
        assert not p_phys["is_virtual"]

    for _ in range(20):
        p_virt = choose_profile(server_type="virtual", root=root, rng=rng)
        assert p_virt is not None
        assert p_virt["is_virtual"]


def test_rotate_node_profile_server_type(setup_mock_catalog):
    root = setup_mock_catalog
    choice = rotate_node_profile(1, server_type="virtual", root=root)
    assert choice is not None
    assert choice.is_virtual is True
    assert "virtual" in choice.tags

    choice_phys = rotate_node_profile(1, server_type="physical", root=root)
    assert choice_phys is not None
    assert choice_phys.is_virtual is False

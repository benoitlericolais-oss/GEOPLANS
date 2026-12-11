from geoplans5.domain.symbologie import couleur_reseau
def test_couleurs():
    assert couleur_reseau("GAZ") == "#FFCC00"
    assert couleur_reseau("GAZ", "#123456") == "#123456"
    assert couleur_reseau("INCONNU") == "#808080"

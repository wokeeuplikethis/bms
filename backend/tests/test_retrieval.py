from app.services.retrieval import reciprocal_rank_fusion


def test_reciprocal_rank_fusion_rewards_results_ranked_by_multiple_methods():
    fused = reciprocal_rank_fusion({
        "lexical": ["a", "b", "c"],
        "similarity": ["b", "a", "d"],
    })
    by_id = {identifier: (score, methods) for identifier, score, methods in fused}
    assert fused[0][0] == "a" or fused[0][0] == "b"
    assert set(by_id["a"][1]) == {"lexical", "similarity"}
    assert set(by_id["b"][1]) == {"lexical", "similarity"}
    assert by_id["a"][0] > by_id["c"][0]
    assert by_id["b"][0] > by_id["d"][0]


def test_reciprocal_rank_fusion_ignores_duplicate_ids_within_one_ranking():
    fused = reciprocal_rank_fusion({"lexical": ["a", "a", "b"]})
    assert [identifier for identifier, _, _ in fused] == ["a", "b"]


def test_reciprocal_rank_fusion_requires_positive_constant():
    import pytest

    with pytest.raises(ValueError):
        reciprocal_rank_fusion({"lexical": ["a"]}, k=0)

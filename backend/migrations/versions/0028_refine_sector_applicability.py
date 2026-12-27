"""Refine sector rules for extractive and financial activities.

Revision ID: 0028_refine_sector_applicability
Revises: 0027_fns_rss_configuration
"""
from alembic import op

revision = "0028_refine_sector_applicability"
down_revision = "0027_fns_rss_configuration"
branch_labels = None
depends_on = None


def upgrade():
    # Mining (OKVED 05–09) is not manufacturing (OKVED 10–33).
    op.execute("""
        UPDATE applicability_rules
        SET conditions = '{"okved_prefixes":["10","11","12","13","14","15","16","17","18","19","20","21","22","23","24","25","26","27","28","29","30","31","32","33"]}'::jsonb,
            version = version + 1,
            updated_at = now()
        WHERE slug = 'sector-manufacturing'
    """)

    op.execute("""
        INSERT INTO applicability_rules
            (id, slug, topic, conditions, include_terms, exclude_terms, weight, explanation, version, is_active)
        VALUES
            (
                gen_random_uuid(),
                'sector-extractive',
                'добыча полезных ископаемых и недропользование',
                '{"okved_prefixes":["05","06","07","08","09"]}'::jsonb,
                '["добыч","недропольз","месторожд","горнодобыва","нефтегаз","скважин","угольн","руд"]'::jsonb,
                '[]'::jsonb,
                75,
                'Тема относится к добыче полезных ископаемых и использованию недр. Применимость зависит от лицензии, участка, вида сырья и конкретного вида работ.',
                1,
                TRUE
            )
        ON CONFLICT (slug) DO NOTHING
    """)

    # Financial-market registers must not be presented as generic licensing
    # obligations to an unrelated small business.
    op.execute("""
        UPDATE applicability_rules
        SET exclude_terms = '["лицензий бирж","клиринговой деятельности","торговых систем","профессиональных участников финансового рынка"]'::jsonb,
            version = version + 1,
            updated_at = now()
        WHERE slug = 'business-licensing'
    """)

    op.execute("""
        INSERT INTO applicability_rules
            (id, slug, topic, conditions, include_terms, exclude_terms, weight, explanation, version, is_active)
        VALUES
            (
                gen_random_uuid(),
                'sector-financial-market',
                'финансовый рынок и лицензии финансовых организаций',
                '{"okved_prefixes":["64","65","66"]}'::jsonb,
                '["лицензий бирж","клиринговой деятельности","торговых систем","профессиональных участников финансового рынка"]'::jsonb,
                '[]'::jsonb,
                75,
                'Материал относится к регулированию профессиональных участников финансового рынка. Сверьте вид деятельности и статус организации с первоисточником.',
                1,
                TRUE
            )
        ON CONFLICT (slug) DO NOTHING
    """)


def downgrade():
    op.execute("""
        DELETE FROM applicability_rules
        WHERE slug IN ('sector-extractive', 'sector-financial-market')
    """)
    op.execute("""
        UPDATE applicability_rules
        SET conditions = '{"okved_prefixes":["05","06","07","08","09","10","11","12","13","14","15","16","17","18","19","20","21","22","23","24","25","26","27","28","29","30","31","32","33"]}'::jsonb,
            exclude_terms = '[]'::jsonb,
            version = version + 1,
            updated_at = now()
        WHERE slug IN ('sector-manufacturing', 'business-licensing')
    """)

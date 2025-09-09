INSERT INTO seed_meta (key, value) VALUES
('witness_boosts', jsonb_build_object(
  'checkpoint_prior', 0.10,
  'scripture_anchor', 0.25,
  'inheritance_edge', 0.35,
  'roles_61_72', 0.30,
  'scar_context', 0.15,
  'namespace_match', 0.20,
  'dense_bonus', 0.10
))
ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value;

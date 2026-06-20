-- 135: Add enable_yearly_pricing to platform config

BEGIN;

ALTER TABLE public.bwana_platform_config
ADD COLUMN IF NOT EXISTS enable_yearly_pricing boolean NOT NULL DEFAULT false;

COMMENT ON COLUMN public.bwana_platform_config.enable_yearly_pricing IS
    'Toggles whether yearly pricing and yearly tab are visible on the frontend.';

COMMIT;

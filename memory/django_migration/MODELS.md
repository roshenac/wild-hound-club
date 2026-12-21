# SQLAlchemy model inventory (generated from orm Base.metadata)

Totals: 48 tables, 78 foreign keys (CASCADE 53, SET NULL 24, RESTRICT 1), 12 unique constraints, 51 indexes, 26 check constraints.

## achievements  (8 columns; PK: id)
- Types: TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: dog_id→dogs.id (CASCADE); user_id→users.user_id (CASCADE)
- Unique: (key)
- Indexes: 2

## admin_files  (8 columns; PK: id)
- Types: BIGINT, BOOLEAN, TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: uploaded_by→users.user_id (SET NULL)
- Indexes: 1 (expression: ix_admin_files_deleted_created)

## adventure_favourites  (3 columns; PK: user_id, adventure_id — composite)
- Types: TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: adventure_id→adventures.id (CASCADE); user_id→users.user_id (CASCADE)

## adventure_reviews  (11 columns; PK: id)
- Types: SMALLINT, TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: adventure_id→adventures.id (CASCADE); dog_id→dogs.id (SET NULL); user_id→users.user_id (CASCADE)
- Unique: (adventure_id, user_id)
- Indexes: 2 (expression: ix_adventure_reviews_status_updated)
- Check constraints: 2

## adventures  (18 columns; PK: id)
- Types: BOOLEAN, FLOAT, JSONB, TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: image_file_id→admin_files.id (SET NULL)
- Unique: (seed_key)
- Check constraints: 1

## app_config  (3 columns; PK: key)
- Types: JSONB, TEXT, TIMESTAMP WITH TIME ZONE

## contact_messages  (9 columns; PK: id)
- Types: BOOLEAN, TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: user_id→users.user_id (CASCADE)
- Indexes: 1

## deletion_log  (3 columns; PK: id)
- Types: BIGINT, INTEGER, TIMESTAMP WITH TIME ZONE

## dogs  (8 columns; PK: id)
- Types: BOOLEAN, DATE, TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: owner_id→users.user_id (CASCADE)
- Indexes: 1

## emergency_plans  (11 columns; PK: user_id)
- Types: TEXT, TIMESTAMP WITH TIME ZONE
- FKs: user_id→users.user_id (CASCADE)

## event_bookings  (20 columns; PK: id)
- Types: BOOLEAN, INTEGER, TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: dog_id→dogs.id (CASCADE); event_id→events.id (CASCADE); owner_id→users.user_id (CASCADE)
- Indexes: 4
- Check constraints: 3

## events  (13 columns; PK: id)
- Types: BOOLEAN, INTEGER, TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: skill_slug→skills.slug (SET NULL)
- Indexes: 1
- Check constraints: 2

## files  (12 columns; PK: id)
- Types: BIGINT, BOOLEAN, TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: dog_id→dogs.id (SET NULL); log_id→training_logs.id (SET NULL); owner_id→users.user_id (SET NULL); pod_id→pods.id (SET NULL)
- Indexes: 5

## geo_cache  (5 columns; PK: q)
- Types: FLOAT, TEXT, TIMESTAMP WITH TIME ZONE

## medical_cards  (10 columns; PK: dog_id)
- Types: TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: dog_id→dogs.id (CASCADE); user_id→users.user_id (CASCADE)
- Indexes: 1

## milestones  (8 columns; PK: key)
- Types: BOOLEAN, INTEGER, TEXT, TIMESTAMP WITH TIME ZONE
- Check constraints: 1

## notifications  (6 columns; PK: id)
- Types: BOOLEAN, TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: user_id→users.user_id (CASCADE)
- Indexes: 1 (expression: ix_notifications_user_created)

## pack_members  (4 columns; PK: pack_id, user_id — composite)
- Types: SMALLINT, TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: pack_id→packs.id (CASCADE); user_id→users.user_id (CASCADE)
- Indexes: 1

## pack_message_photos  (5 columns; PK: id)
- Types: SMALLINT, TEXT, UUID
- FKs: message_id→pack_messages.id (CASCADE)
- Indexes: 1

## pack_messages  (7 columns; PK: id)
- Types: BOOLEAN, TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: pack_id→packs.id (CASCADE); user_id→users.user_id (CASCADE)
- Indexes: 1 (expression: ix_pack_messages_pack_created)

## pack_profiles  (11 columns; PK: user_id)
- Types: BOOLEAN, TEXT, TEXT[], TIMESTAMP WITH TIME ZONE
- FKs: user_id→users.user_id (CASCADE)
- Check constraints: 1

## pack_walk_responses  (4 columns; PK: walk_id, user_id — composite)
- Types: TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: user_id→users.user_id (CASCADE); walk_id→pack_walks.id (CASCADE)
- Check constraints: 1

## pack_walks  (10 columns; PK: id)
- Types: BOOLEAN, TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: adventure_id→adventures.id (SET NULL); created_by→users.user_id (CASCADE); pack_id→packs.id (CASCADE)
- Indexes: 1

## packing_checklists  (3 columns; PK: user_id)
- Types: TEXT, TEXT[], TIMESTAMP WITH TIME ZONE
- FKs: user_id→users.user_id (CASCADE)

## packs  (10 columns; PK: id)
- Types: JSONB, TEXT, TEXT[], TIMESTAMP WITH TIME ZONE, UUID
- FKs: decided_by→users.user_id (SET NULL)
- Indexes: 1
- Check constraints: 1

## payment_transactions  (35 columns; PK: id)
- Types: BOOLEAN, INTEGER, JSONB, TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: booking_id→event_bookings.id (SET NULL); dog_id→dogs.id (SET NULL); skill_slug→skills.slug (SET NULL); user_id→users.user_id (SET NULL)
- Unique: (session_id)
- Indexes: 3 (expression: ix_payment_transactions_user_created)
- Check constraints: 1

## pod_checkins  (9 columns; PK: id)
- Types: SMALLINT, TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: dog_id→dogs.id (CASCADE); pod_id→pods.id (CASCADE); user_id→users.user_id (CASCADE)
- Unique: (pod_id, user_id, week)
- Check constraints: 1

## pod_members  (10 columns; PK: id)
- Types: BOOLEAN, TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: dog_id→dogs.id (CASCADE); pod_id→pods.id (CASCADE); user_id→users.user_id (CASCADE)
- Unique: (pod_id, user_id)
- Indexes: 2

## pod_messages  (8 columns; PK: id)
- Types: BOOLEAN, TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: media_id→files.id (SET NULL); pod_id→pods.id (CASCADE); user_id→users.user_id (CASCADE)
- Indexes: 1 (expression: ix_pod_messages_pod_created)

## pods  (17 columns; PK: id)
- Types: BOOLEAN, DATE, SMALLINT, TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: skill_slug→skills.slug (SET NULL)
- Indexes: 2

## points_ledger  (7 columns; PK: id)
- Types: INTEGER, TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: dog_id→dogs.id (CASCADE); owner_id→users.user_id (CASCADE)
- Unique: (source_key)
- Indexes: 1 (expression: ix_points_ledger_dog_created)

## reports  (8 columns; PK: id)
- Types: TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: reporter_id→users.user_id (CASCADE)
- Indexes: 1 (expression: ix_reports_created)
- Check constraints: 2

## reward_claims  (12 columns; PK: id)
- Types: BOOLEAN, JSONB, TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: dog_id→dogs.id (CASCADE); milestone_key→milestones.key (RESTRICT); owner_id→users.user_id (CASCADE)
- Unique: (dog_id, milestone_key)
- Indexes: 2 (expression: ix_reward_claims_created)

## shop_order_lines  (8 columns; PK: id)
- Types: INTEGER, SMALLINT, TEXT, UUID
- FKs: order_id→shop_orders.id (CASCADE); product_id→shop_products.id (SET NULL)
- Indexes: 1
- Check constraints: 1

## shop_orders  (16 columns; PK: id)
- Types: BOOLEAN, INTEGER, TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: user_id→users.user_id (SET NULL)
- Unique: (session_id)
- Indexes: 1 (expression: ix_shop_orders_user_created)
- Check constraints: 1

## shop_product_sizes  (4 columns; PK: product_id, size — composite)
- Types: INTEGER, SMALLINT, TEXT
- FKs: product_id→shop_products.id (CASCADE)
- Check constraints: 2

## shop_products  (12 columns; PK: id)
- Types: BOOLEAN, INTEGER, TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: image_file_id→admin_files.id (SET NULL); requires_skill→skills.slug (SET NULL)
- Check constraints: 2

## site_content  (3 columns; PK: key)
- Types: JSONB, TEXT, TIMESTAMP WITH TIME ZONE

## skill_passes  (5 columns; PK: id)
- Types: TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: dog_id→dogs.id (CASCADE); skill_slug→skills.slug (CASCADE)
- Unique: (dog_id, skill_slug)

## skill_unlocks  (7 columns; PK: id)
- Types: TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: dog_id→dogs.id (CASCADE); granted_by→users.user_id (SET NULL); owner_id→users.user_id (CASCADE); skill_slug→skills.slug (CASCADE)
- Unique: (dog_id, skill_slug)
- Indexes: 1

## skills  (9 columns; PK: slug)
- Types: BOOLEAN, INTEGER, JSONB, TEXT, TIMESTAMP WITH TIME ZONE
- Indexes: 1

## stage_progress  (12 columns; PK: id)
- Types: SMALLINT, SMALLINT[], TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: approved_by→users.user_id (SET NULL); dog_id→dogs.id (CASCADE); owner_id→users.user_id (CASCADE); skill_slug→skills.slug (CASCADE)
- Unique: (dog_id, skill_slug, stage)
- Indexes: 1
- Check constraints: 1

## training_logs  (15 columns; PK: id)
- Types: BOOLEAN, DATE, INTEGER, SMALLINT, TEXT, TIMESTAMP WITH TIME ZONE, UUID
- FKs: dog_id→dogs.id (CASCADE); owner_id→users.user_id (CASCADE); pod_id→pods.id (SET NULL); skill_slug→skills.slug (SET NULL)
- Indexes: 3 (expression: ix_training_logs_owner_date)
- Check constraints: 2

## user_favourite_skills  (3 columns; PK: user_id, skill_slug — composite)
- Types: TEXT, TIMESTAMP WITH TIME ZONE
- FKs: skill_slug→skills.slug (CASCADE); user_id→users.user_id (CASCADE)

## users  (23 columns; PK: user_id)
- Types: BOOLEAN, TEXT, TIMESTAMP WITH TIME ZONE
- Indexes: 3 (expression: ix_users_env_created)
- Check constraints: 1

## waitlist  (11 columns; PK: id)
- Types: BOOLEAN, TEXT, TIMESTAMP WITH TIME ZONE, UUID
- Indexes: 2 (partial: uq_waitlist_email_live)

## waitlist_attempts  (3 columns; PK: id)
- Types: BIGINT, TEXT, TIMESTAMP WITH TIME ZONE
- Indexes: 2

## weather_cache  (3 columns; PK: key)
- Types: JSONB, TEXT, TIMESTAMP WITH TIME ZONE

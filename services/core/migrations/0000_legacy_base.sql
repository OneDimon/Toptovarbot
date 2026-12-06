CREATE TABLE IF NOT EXISTS public.categories_product (
    id bigint NOT NULL,
    category_one character varying(50),
    category_two character varying(50),
    category_three character varying(50)
);

CREATE SEQUENCE IF NOT EXISTS public.categories_product_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.categories_product_id_seq OWNED BY public.categories_product.id;

CREATE TABLE IF NOT EXISTS public.categories_search (
    id bigint NOT NULL,
    category text NOT NULL,
    datetime date NOT NULL,
    user_id bigint NOT NULL,
    result text,
    link text
);

CREATE SEQUENCE IF NOT EXISTS public.categories_search_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.categories_search_id_seq OWNED BY public.categories_search.id;

CREATE TABLE IF NOT EXISTS public.coin_transactions (
    id bigint NOT NULL,
    user_id bigint NOT NULL,
    type character varying(30) NOT NULL,
    coins_amount numeric(12,4) NOT NULL,
    rub_amount numeric(12,2),
    yuan_rate numeric(12,4),
    payment_method character varying(30),
    payment_id character varying(200),
    status character varying(20) DEFAULT 'pending'::character varying NOT NULL,
    description text,
    metadata jsonb,
    created_at timestamp without time zone DEFAULT now(),
    completed_at timestamp without time zone
);

CREATE SEQUENCE IF NOT EXISTS public.coin_transactions_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.coin_transactions_id_seq OWNED BY public.coin_transactions.id;

CREATE TABLE IF NOT EXISTS public.coins_wallet (
    user_id bigint NOT NULL,
    coins_balance numeric(12,4) DEFAULT 0 NOT NULL,
    rub_spent_total numeric(12,2) DEFAULT 0 NOT NULL,
    created_at timestamp without time zone DEFAULT now(),
    updated_at timestamp without time zone DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.confirm_location_seller (
    id bigint NOT NULL,
    seller_id bigint NOT NULL,
    loader_id bigint NOT NULL,
    confirmind_id bigint,
    text_address text,
    comment_loader text,
    photo character varying(50),
    date_confirmed timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    checked boolean NOT NULL,
    comment_admin text,
    confirmed boolean DEFAULT false NOT NULL
);

CREATE SEQUENCE IF NOT EXISTS public.confirm_location_seller_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.confirm_location_seller_id_seq OWNED BY public.confirm_location_seller.id;

CREATE TABLE IF NOT EXISTS public.contacts (
    id bigint NOT NULL,
    user_id bigint NOT NULL,
    contacts character varying(50),
    contacts_type character varying(50),
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);

CREATE SEQUENCE IF NOT EXISTS public.contacts_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.contacts_id_seq OWNED BY public.contacts.id;

CREATE TABLE IF NOT EXISTS public.delivery_order (
    id bigint NOT NULL,
    buyer_id bigint NOT NULL,
    loader_id bigint,
    seller_id bigint,
    description text NOT NULL,
    address_from character varying(500) NOT NULL,
    address_to character varying(500) NOT NULL,
    status character varying(50) DEFAULT 'new'::character varying NOT NULL,
    photo_done text,
    comment_done text,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    taken_at timestamp without time zone,
    in_progress_at timestamp without time zone,
    done_at timestamp without time zone
);

CREATE SEQUENCE IF NOT EXISTS public.delivery_order_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.delivery_order_id_seq OWNED BY public.delivery_order.id;

CREATE TABLE IF NOT EXISTS public.exchange_rates (
    currency character varying(10) NOT NULL,
    rate_to_rub numeric(12,4) NOT NULL,
    source character varying(50) DEFAULT 'cbr.ru'::character varying,
    fetched_at timestamp without time zone DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.history_transaction (
    id bigint NOT NULL,
    user_id bigint NOT NULL,
    amount numeric(10,2) NOT NULL,
    amount_rub numeric(10,2) NOT NULL,
    type character varying(100) NOT NULL,
    date_time timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);

CREATE SEQUENCE IF NOT EXISTS public.history_transaction_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.history_transaction_id_seq OWNED BY public.history_transaction.id;

CREATE TABLE IF NOT EXISTS public.location (
    id bigint NOT NULL,
    user_id bigint NOT NULL,
    name_of_place character varying(50),
    sector character varying(50),
    building character varying(50),
    floar character varying(50),
    line character varying(50),
    place character varying(50),
    address character varying(50),
    photo character varying(100),
    checked boolean DEFAULT false NOT NULL,
    checked_at timestamp without time zone DEFAULT '1970-01-01 00:00:00'::timestamp without time zone NOT NULL,
    verified boolean DEFAULT false NOT NULL,
    verified_at timestamp without time zone,
    qr_token character varying(100),
    qr_token_expires_at timestamp without time zone,
    photo_media_id uuid,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);

CREATE SEQUENCE IF NOT EXISTS public.location_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.location_id_seq OWNED BY public.location.id;

CREATE TABLE IF NOT EXISTS public.location_loader (
    id bigint NOT NULL,
    user_id bigint NOT NULL,
    name_of_place character varying(50),
    sector character varying(50),
    building character varying(50),
    floar character varying(50),
    address character varying(50)
);

CREATE SEQUENCE IF NOT EXISTS public.location_loader_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.location_loader_id_seq OWNED BY public.location_loader.id;

CREATE TABLE IF NOT EXISTS public.location_loader_lines (
    id bigint NOT NULL,
    location_loader_id bigint NOT NULL,
    line character varying(50)
);

CREATE SEQUENCE IF NOT EXISTS public.location_loader_lines_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.location_loader_lines_id_seq OWNED BY public.location_loader_lines.id;

CREATE TABLE IF NOT EXISTS public.product (
    id bigint NOT NULL,
    user_id bigint NOT NULL,
    name character varying(100) NOT NULL,
    description character varying(1000) NOT NULL,
    category character varying(100) NOT NULL,
    category_two character varying(100) NOT NULL,
    category_three character varying(100) NOT NULL,
    price integer NOT NULL,
    photo character varying(1000) NOT NULL,
    date_publication date NOT NULL,
    available boolean DEFAULT true,
    publication_status character varying(32) DEFAULT 'saved'::character varying NOT NULL,
    delivery_error text,
    outbox_event_id bigint,
    published_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);

CREATE SEQUENCE IF NOT EXISTS public.product_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.product_id_seq OWNED BY public.product.id;

CREATE TABLE IF NOT EXISTS public.rank_config (
    rank_name character varying(50) NOT NULL,
    min_nso bigint DEFAULT 0 NOT NULL,
    min_lo_month bigint DEFAULT 0 NOT NULL,
    min_lgo_month bigint DEFAULT 0 NOT NULL,
    discount_lo_pct numeric(5,2) DEFAULT 0 NOT NULL,
    discount_go_min_pct numeric(5,2) DEFAULT 0 NOT NULL,
    discount_go_max_pct numeric(5,2) DEFAULT 0 NOT NULL,
    subscription_cost bigint DEFAULT 0 NOT NULL,
    sort_order integer DEFAULT 0 NOT NULL
);

CREATE TABLE IF NOT EXISTS public.referral (
    id bigint NOT NULL,
    user_id bigint NOT NULL,
    link character varying(1000) NOT NULL,
    referrer_id bigint NOT NULL,
    points bigint,
    group_points bigint,
    sop bigint,
    status character varying(100),
    last_status character varying(100),
    balance bigint,
    potential_status character varying(100)
);

CREATE SEQUENCE IF NOT EXISTS public.referral_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.referral_id_seq OWNED BY public.referral.id;

CREATE TABLE IF NOT EXISTS public.request_response_seller (
    id bigint NOT NULL,
    date_request timestamp without time zone NOT NULL,
    id_buyer bigint NOT NULL,
    id_seller bigint NOT NULL,
    status character varying(50),
    link_photo character varying(1000),
    category character varying(100),
    name_product character varying(100),
    response character varying(100),
    date_next_request timestamp without time zone,
    hash_request character varying(100)
);

CREATE SEQUENCE IF NOT EXISTS public.request_response_seller_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.request_response_seller_id_seq OWNED BY public.request_response_seller.id;

CREATE TABLE IF NOT EXISTS public.response_seller (
    id bigint NOT NULL,
    id_seller bigint NOT NULL,
    link_photo character varying(1000),
    name_product character varying(100),
    price character varying(100),
    hash_response character varying(100),
    quantity_product character varying(100)
);

CREATE SEQUENCE IF NOT EXISTS public.response_seller_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.response_seller_id_seq OWNED BY public.response_seller.id;

CREATE TABLE IF NOT EXISTS public.schema_migrations (
    id integer NOT NULL,
    filename text NOT NULL,
    applied_at timestamp without time zone DEFAULT now()
);

CREATE SEQUENCE IF NOT EXISTS public.schema_migrations_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.schema_migrations_id_seq OWNED BY public.schema_migrations.id;

CREATE TABLE IF NOT EXISTS public.statistic_events (
    id integer NOT NULL,
    user_id bigint NOT NULL,
    event_type text NOT NULL,
    "timestamp" timestamp without time zone DEFAULT now(),
    meta jsonb
);

CREATE SEQUENCE IF NOT EXISTS public.statistic_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.statistic_events_id_seq OWNED BY public.statistic_events.id;

CREATE TABLE IF NOT EXISTS public.system_info (
    id bigint NOT NULL,
    name character varying(100) NOT NULL,
    value character varying(1000) NOT NULL
);

CREATE SEQUENCE IF NOT EXISTS public.system_info_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.system_info_id_seq OWNED BY public.system_info.id;

CREATE TABLE IF NOT EXISTS public.user_rating_cache (
    user_id bigint NOT NULL,
    avg_rating numeric(3,2) DEFAULT 0 NOT NULL,
    total_reviews integer DEFAULT 0 NOT NULL,
    positive_count integer DEFAULT 0 NOT NULL,
    negative_count integer DEFAULT 0 NOT NULL,
    as_seller_avg numeric(3,2),
    as_buyer_avg numeric(3,2),
    as_loader_avg numeric(3,2),
    updated_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS public.user_reviews (
    id bigint NOT NULL,
    author_id bigint NOT NULL,
    target_id bigint NOT NULL,
    rating smallint NOT NULL,
    review_text text,
    interaction_type character varying(30) NOT NULL,
    interaction_ref bigint,
    target_role character varying(20) NOT NULL,
    is_verified boolean DEFAULT false NOT NULL,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT user_reviews_rating_check CHECK (((rating >= 1) AND (rating <= 5)))
);

CREATE SEQUENCE IF NOT EXISTS public.user_reviews_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.user_reviews_id_seq OWNED BY public.user_reviews.id;

CREATE TABLE IF NOT EXISTS public.users (
    id bigint NOT NULL,
    user_id bigint NOT NULL,
    city character varying(100),
    subscription boolean,
    date_of_registration date,
    date_end_subscription timestamp without time zone,
    organization character varying(100),
    name character varying(100),
    offerta boolean DEFAULT false,
    tfone character varying(100),
    rights text DEFAULT 'user'::text NOT NULL,
    active_role character varying(32)
);

CREATE SEQUENCE IF NOT EXISTS public.users_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.users_id_seq OWNED BY public.users.id;

CREATE TABLE IF NOT EXISTS public.verification_contact_checks (
    id bigint NOT NULL,
    task_id bigint NOT NULL,
    contact_type character varying(30) NOT NULL,
    expected_value text NOT NULL,
    submitted_value text,
    is_match boolean DEFAULT false NOT NULL,
    checked_at timestamp without time zone DEFAULT now()
);

CREATE SEQUENCE IF NOT EXISTS public.verification_contact_checks_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.verification_contact_checks_id_seq OWNED BY public.verification_contact_checks.id;

CREATE TABLE IF NOT EXISTS public.verification_tasks (
    id bigint NOT NULL,
    seller_id bigint NOT NULL,
    verifier_id bigint,
    status character varying(20) DEFAULT 'pending'::character varying NOT NULL,
    taken_at timestamp without time zone,
    confirmed_at timestamp without time zone,
    contacts_matched integer DEFAULT 0 NOT NULL,
    location_photo character varying(200),
    bonus_paid boolean DEFAULT false NOT NULL,
    bonus_amount integer DEFAULT 5 NOT NULL,
    created_at timestamp without time zone DEFAULT now(),
    expires_at timestamp without time zone DEFAULT (now() + '72:00:00'::interval)
);

CREATE SEQUENCE IF NOT EXISTS public.verification_tasks_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.verification_tasks_id_seq OWNED BY public.verification_tasks.id;

CREATE TABLE IF NOT EXISTS public.withdrawal_requests (
    id bigint NOT NULL,
    user_id bigint NOT NULL,
    coins_amount numeric(12,4) NOT NULL,
    rub_amount numeric(12,2) NOT NULL,
    yuan_rate numeric(12,4) NOT NULL,
    wallet_address text NOT NULL,
    wallet_type character varying(30) NOT NULL,
    status character varying(20) DEFAULT 'pending'::character varying,
    admin_comment text,
    created_at timestamp without time zone DEFAULT now(),
    processed_at timestamp without time zone
);

CREATE SEQUENCE IF NOT EXISTS public.withdrawal_requests_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.withdrawal_requests_id_seq OWNED BY public.withdrawal_requests.id;

ALTER TABLE ONLY public.categories_product ALTER COLUMN id SET DEFAULT nextval('public.categories_product_id_seq'::regclass);

ALTER TABLE ONLY public.categories_search ALTER COLUMN id SET DEFAULT nextval('public.categories_search_id_seq'::regclass);

ALTER TABLE ONLY public.coin_transactions ALTER COLUMN id SET DEFAULT nextval('public.coin_transactions_id_seq'::regclass);

ALTER TABLE ONLY public.confirm_location_seller ALTER COLUMN id SET DEFAULT nextval('public.confirm_location_seller_id_seq'::regclass);

ALTER TABLE ONLY public.contacts ALTER COLUMN id SET DEFAULT nextval('public.contacts_id_seq'::regclass);

ALTER TABLE ONLY public.delivery_order ALTER COLUMN id SET DEFAULT nextval('public.delivery_order_id_seq'::regclass);

ALTER TABLE ONLY public.history_transaction ALTER COLUMN id SET DEFAULT nextval('public.history_transaction_id_seq'::regclass);

ALTER TABLE ONLY public.location ALTER COLUMN id SET DEFAULT nextval('public.location_id_seq'::regclass);

ALTER TABLE ONLY public.location_loader ALTER COLUMN id SET DEFAULT nextval('public.location_loader_id_seq'::regclass);

ALTER TABLE ONLY public.location_loader_lines ALTER COLUMN id SET DEFAULT nextval('public.location_loader_lines_id_seq'::regclass);

ALTER TABLE ONLY public.product ALTER COLUMN id SET DEFAULT nextval('public.product_id_seq'::regclass);

ALTER TABLE ONLY public.referral ALTER COLUMN id SET DEFAULT nextval('public.referral_id_seq'::regclass);

ALTER TABLE ONLY public.request_response_seller ALTER COLUMN id SET DEFAULT nextval('public.request_response_seller_id_seq'::regclass);

ALTER TABLE ONLY public.response_seller ALTER COLUMN id SET DEFAULT nextval('public.response_seller_id_seq'::regclass);

ALTER TABLE ONLY public.schema_migrations ALTER COLUMN id SET DEFAULT nextval('public.schema_migrations_id_seq'::regclass);

ALTER TABLE ONLY public.statistic_events ALTER COLUMN id SET DEFAULT nextval('public.statistic_events_id_seq'::regclass);

ALTER TABLE ONLY public.system_info ALTER COLUMN id SET DEFAULT nextval('public.system_info_id_seq'::regclass);

ALTER TABLE ONLY public.user_reviews ALTER COLUMN id SET DEFAULT nextval('public.user_reviews_id_seq'::regclass);

ALTER TABLE ONLY public.users ALTER COLUMN id SET DEFAULT nextval('public.users_id_seq'::regclass);

ALTER TABLE ONLY public.verification_contact_checks ALTER COLUMN id SET DEFAULT nextval('public.verification_contact_checks_id_seq'::regclass);

ALTER TABLE ONLY public.verification_tasks ALTER COLUMN id SET DEFAULT nextval('public.verification_tasks_id_seq'::regclass);

ALTER TABLE ONLY public.withdrawal_requests ALTER COLUMN id SET DEFAULT nextval('public.withdrawal_requests_id_seq'::regclass);

DO $$ BEGIN
ALTER TABLE ONLY public.categories_product
    ADD CONSTRAINT categories_product_pkey PRIMARY KEY (id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.categories_search
    ADD CONSTRAINT categories_search_pkey PRIMARY KEY (id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.coin_transactions
    ADD CONSTRAINT coin_transactions_pkey PRIMARY KEY (id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.coins_wallet
    ADD CONSTRAINT coins_wallet_pkey PRIMARY KEY (user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.confirm_location_seller
    ADD CONSTRAINT confirm_location_seller_pkey PRIMARY KEY (id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.contacts
    ADD CONSTRAINT contacts_pkey PRIMARY KEY (id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.delivery_order
    ADD CONSTRAINT delivery_order_pkey PRIMARY KEY (id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.exchange_rates
    ADD CONSTRAINT exchange_rates_pkey PRIMARY KEY (currency);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.history_transaction
    ADD CONSTRAINT history_transaction_pkey PRIMARY KEY (id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.location_loader_lines
    ADD CONSTRAINT location_loader_lines_pkey PRIMARY KEY (id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.location_loader
    ADD CONSTRAINT location_loader_pkey PRIMARY KEY (id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.location_loader
    ADD CONSTRAINT location_loader_user_id_unique UNIQUE (user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.location
    ADD CONSTRAINT location_pkey PRIMARY KEY (id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.location
    ADD CONSTRAINT location_qr_token_key UNIQUE (qr_token);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.product
    ADD CONSTRAINT product_pkey PRIMARY KEY (id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.rank_config
    ADD CONSTRAINT rank_config_pkey PRIMARY KEY (rank_name);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.referral
    ADD CONSTRAINT referral_pkey PRIMARY KEY (id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.request_response_seller
    ADD CONSTRAINT request_response_seller_pkey PRIMARY KEY (id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.response_seller
    ADD CONSTRAINT response_seller_pkey PRIMARY KEY (id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.schema_migrations
    ADD CONSTRAINT schema_migrations_filename_key UNIQUE (filename);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.schema_migrations
    ADD CONSTRAINT schema_migrations_pkey PRIMARY KEY (id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.statistic_events
    ADD CONSTRAINT statistic_events_pkey PRIMARY KEY (id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.system_info
    ADD CONSTRAINT system_info_name_key UNIQUE (name);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.system_info
    ADD CONSTRAINT system_info_pkey PRIMARY KEY (id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.referral
    ADD CONSTRAINT unique_user_id UNIQUE (user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.user_rating_cache
    ADD CONSTRAINT user_rating_cache_pkey PRIMARY KEY (user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.user_reviews
    ADD CONSTRAINT user_reviews_author_id_interaction_type_interaction_ref_key UNIQUE (author_id, interaction_type, interaction_ref);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.user_reviews
    ADD CONSTRAINT user_reviews_pkey PRIMARY KEY (id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_user_id_key UNIQUE (user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.verification_contact_checks
    ADD CONSTRAINT verification_contact_checks_pkey PRIMARY KEY (id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.verification_tasks
    ADD CONSTRAINT verification_tasks_pkey PRIMARY KEY (id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.verification_tasks
    ADD CONSTRAINT verification_tasks_seller_id_status_key UNIQUE (seller_id, status);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.withdrawal_requests
    ADD CONSTRAINT withdrawal_requests_pkey PRIMARY KEY (id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

CREATE UNIQUE INDEX IF NOT EXISTS categories_product_category_three_key ON public.categories_product USING btree (category_three);

CREATE INDEX IF NOT EXISTS idx_categories_product_cat1_lower ON public.categories_product USING btree (lower((category_one)::text));

CREATE INDEX IF NOT EXISTS idx_categories_product_cat2_lower ON public.categories_product USING btree (lower((category_two)::text));

CREATE INDEX IF NOT EXISTS idx_categories_product_cat3_lower ON public.categories_product USING btree (lower((category_three)::text));

CREATE INDEX IF NOT EXISTS idx_categories_search_link ON public.categories_search USING btree (link);

CREATE INDEX IF NOT EXISTS idx_coin_tx_method ON public.coin_transactions USING btree (payment_method);

CREATE INDEX IF NOT EXISTS idx_coin_tx_payment ON public.coin_transactions USING btree (payment_id);

CREATE INDEX IF NOT EXISTS idx_coin_tx_status ON public.coin_transactions USING btree (status);

CREATE INDEX IF NOT EXISTS idx_coin_tx_user ON public.coin_transactions USING btree (user_id);

CREATE INDEX IF NOT EXISTS idx_contacts_user_id ON public.contacts USING btree (user_id);

CREATE INDEX IF NOT EXISTS idx_contacts_user_type ON public.contacts USING btree (user_id, contacts_type);

CREATE INDEX IF NOT EXISTS idx_delivery_order_buyer_id ON public.delivery_order USING btree (buyer_id);

CREATE INDEX IF NOT EXISTS idx_delivery_order_loader_id ON public.delivery_order USING btree (loader_id);

CREATE INDEX IF NOT EXISTS idx_delivery_order_status ON public.delivery_order USING btree (status);

CREATE INDEX IF NOT EXISTS idx_location_loader_lines_location_id ON public.location_loader_lines USING btree (location_loader_id);

CREATE INDEX IF NOT EXISTS idx_location_user_id ON public.location USING btree (user_id);

CREATE INDEX IF NOT EXISTS idx_product_cat1_lower ON public.product USING btree (lower((category)::text));

CREATE INDEX IF NOT EXISTS idx_product_cat2_lower ON public.product USING btree (lower((category_two)::text));

CREATE INDEX IF NOT EXISTS idx_product_cat3_lower ON public.product USING btree (lower((category_three)::text));

CREATE INDEX IF NOT EXISTS idx_product_publication_status ON public.product USING btree (publication_status);

CREATE INDEX IF NOT EXISTS idx_product_user_date ON public.product USING btree (user_id, date_publication);

CREATE INDEX IF NOT EXISTS idx_reviews_author ON public.user_reviews USING btree (author_id);

CREATE INDEX IF NOT EXISTS idx_reviews_target ON public.user_reviews USING btree (target_id);

CREATE INDEX IF NOT EXISTS idx_reviews_verified ON public.user_reviews USING btree (is_verified);

CREATE INDEX IF NOT EXISTS idx_vtasks_expires ON public.verification_tasks USING btree (expires_at);

CREATE INDEX IF NOT EXISTS idx_vtasks_seller ON public.verification_tasks USING btree (seller_id);

CREATE INDEX IF NOT EXISTS idx_vtasks_status ON public.verification_tasks USING btree (status);

CREATE INDEX IF NOT EXISTS idx_vtasks_verifier ON public.verification_tasks USING btree (verifier_id);

DO $$ BEGIN
ALTER TABLE ONLY public.categories_search
    ADD CONSTRAINT categories_search_category_fkey FOREIGN KEY (category) REFERENCES public.categories_product(category_three);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.categories_search
    ADD CONSTRAINT categories_search_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.coin_transactions
    ADD CONSTRAINT coin_transactions_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.coins_wallet
    ADD CONSTRAINT coins_wallet_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.confirm_location_seller
    ADD CONSTRAINT confirm_location_seller_confirmind_id_fkey FOREIGN KEY (confirmind_id) REFERENCES public.users(user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.confirm_location_seller
    ADD CONSTRAINT confirm_location_seller_loader_id_fkey FOREIGN KEY (loader_id) REFERENCES public.users(user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.confirm_location_seller
    ADD CONSTRAINT confirm_location_seller_seller_id_fkey FOREIGN KEY (seller_id) REFERENCES public.users(user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.contacts
    ADD CONSTRAINT contacts_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.delivery_order
    ADD CONSTRAINT delivery_order_buyer_id_fkey FOREIGN KEY (buyer_id) REFERENCES public.users(user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.delivery_order
    ADD CONSTRAINT delivery_order_loader_id_fkey FOREIGN KEY (loader_id) REFERENCES public.users(user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.delivery_order
    ADD CONSTRAINT delivery_order_seller_id_fkey FOREIGN KEY (seller_id) REFERENCES public.users(user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.history_transaction
    ADD CONSTRAINT history_transaction_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.location_loader_lines
    ADD CONSTRAINT location_loader_lines_location_loader_id_fkey FOREIGN KEY (location_loader_id) REFERENCES public.location_loader(id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.location_loader
    ADD CONSTRAINT location_loader_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.location
    ADD CONSTRAINT location_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.product
    ADD CONSTRAINT product_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.referral
    ADD CONSTRAINT referral_referrer_id_fkey FOREIGN KEY (referrer_id) REFERENCES public.users(user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.referral
    ADD CONSTRAINT referral_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.request_response_seller
    ADD CONSTRAINT request_response_seller_category_fkey FOREIGN KEY (category) REFERENCES public.categories_product(category_three);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.request_response_seller
    ADD CONSTRAINT request_response_seller_id_buyer_fkey FOREIGN KEY (id_buyer) REFERENCES public.users(user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.request_response_seller
    ADD CONSTRAINT request_response_seller_id_seller_fkey FOREIGN KEY (id_seller) REFERENCES public.users(user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.user_rating_cache
    ADD CONSTRAINT user_rating_cache_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.user_reviews
    ADD CONSTRAINT user_reviews_author_id_fkey FOREIGN KEY (author_id) REFERENCES public.users(user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.user_reviews
    ADD CONSTRAINT user_reviews_target_id_fkey FOREIGN KEY (target_id) REFERENCES public.users(user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.verification_contact_checks
    ADD CONSTRAINT verification_contact_checks_task_id_fkey FOREIGN KEY (task_id) REFERENCES public.verification_tasks(id) ON DELETE CASCADE;
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.verification_tasks
    ADD CONSTRAINT verification_tasks_seller_id_fkey FOREIGN KEY (seller_id) REFERENCES public.users(user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.verification_tasks
    ADD CONSTRAINT verification_tasks_verifier_id_fkey FOREIGN KEY (verifier_id) REFERENCES public.users(user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
ALTER TABLE ONLY public.withdrawal_requests
    ADD CONSTRAINT withdrawal_requests_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(user_id);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

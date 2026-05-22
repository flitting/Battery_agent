CREATE DATABASE IF NOT EXISTS battery
CHARACTER SET utf8mb4
COLLATE utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS battery.conversations (
    conversation_id VARCHAR(191) NOT NULL,

    messages_json LONGTEXT NOT NULL,
    user_inputs_json LONGTEXT NOT NULL,
    model_answers_json LONGTEXT NOT NULL,
    image_paths_json LONGTEXT NOT NULL,
    step_logs_json LONGTEXT NOT NULL,

    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
        ON UPDATE CURRENT_TIMESTAMP(6),

    PRIMARY KEY (conversation_id)
)
CHARACTER SET utf8mb4
COLLATE utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS battery.agent_log (
    conversation_id VARCHAR(191) NOT NULL,
    step_index INT UNSIGNED NOT NULL,

    user_input LONGTEXT NOT NULL,
    user_input_at VARCHAR(40) NOT NULL,

    router_input_json LONGTEXT NOT NULL,
    router_output_at VARCHAR(40) NOT NULL,
    router_output_json LONGTEXT NOT NULL,

    function_results_json LONGTEXT NOT NULL,

    answer_input_json LONGTEXT NOT NULL,
    answer_output_at VARCHAR(40) NOT NULL,
    answer_output LONGTEXT NOT NULL,

    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),

    PRIMARY KEY (conversation_id, step_index)
)
CHARACTER SET utf8mb4
COLLATE utf8mb4_unicode_ci;

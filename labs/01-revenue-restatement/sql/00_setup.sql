CREATE SCHEMA IF NOT EXISTS workspace.lab
  COMMENT 'Revenue restatement lab: orders, change feed, daily revenue';

CREATE VOLUME IF NOT EXISTS workspace.lab.raw
  COMMENT 'Landing area for the generated CSV files';

DESCRIBE SCHEMA workspace.lab;

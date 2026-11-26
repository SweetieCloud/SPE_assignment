# System Architecture & Class Diagrams — Asynchronous Web Server Simulation

**Course:** CO3007 – System Performance Evaluation (Phase 2)  
**Team:** SPE-L01  
**Framework:** BkiTevSim (`bkitevsim`) + `websim` + `experiments`  

---

## 1. System Architecture & Event Flow

### 1.1 Layered Module Architecture

```mermaid
flowchart TB
    subgraph Exp["Experiments & Reporting Layer (experiments/)"]
        CLI["run_experiments.py (ExperimentBatchRunner)"]
        CFG["contracts.py (SimulationConfig / SimulationResult)"]
        VER["verification.py (G1 Single-Queue & Jackson)"]
        PLT["plots.py (PurePngChart / Cairo / Matplotlib)"]
    end

    subgraph WebSim["Web Server Queueing Layer (websim/)"]
        NET["network_runner.py (run_simulation / run_experiment)"]
        SRV["web_server.py (WebServerSim & BkiTevSim LPs)"]
        WRK["workloads.py (WorkloadGenerator: arrival, service, routing)"]
        QS["queue_station.py (QueueStation FIFO, c servers, capacity K)"]
        REQ["request.py (Request & VisitRecord)"]
        MET["metrics.py (MetricsCollector & SampleSummary)"]
        THY["theory.py (6 Queue Models & Jackson Solver)"]
    end

    subgraph Core["BkiTevSim Discrete-Event Engine (bkitevsim/)"]
        SIM["Simulation & SimulationOptions"]
        DISP["SequentialEventDispatcher / BkSysCoEventLoop"]
        LQ["LadderQueue (Timestamp Priority Queue)"]
        LP["Event / BkSysLogicalProcess / BkSysCoLogicalProcess"]
    end

    CLI --> CFG
    CLI --> NET
    CLI --> PLT
    NET --> SRV
    NET --> CFG
    VER --> QS
    VER --> MET
    VER --> THY
    SRV --> WRK
    SRV --> QS
    SRV --> REQ
    SRV --> MET
    SRV --> SIM
    SIM --> DISP
    DISP --> LQ
    DISP --> LP
```

### 1.2 Queueing Network Topology & Mode Semantics

```mermaid
flowchart LR
    SRC["WorkloadSourceLP (CV_A, lam)"] -->|"ARRIVE (new)"| Q1["Q1 Receiver (c1=1, K=inf, mu1=500/s)"]
    Q1 -->|"ARRIVE (new)"| ADMIT{"Q2 Admission: n_in_system < K ?"}
    ADMIT -->|"No (n >= K): HTTP 503"| REJ["REQUEST_REJECT -> EXIT_503"]
    ADMIT -->|"Yes"| Q2["Q2 Worker Pool (c2 workers, K capacity, mu2=50/s)"]
    Q2 -->|"Done: prob 1 - p"| EXIT["REQUEST_EXIT -> HTTP 200"]
    Q2 -->|"Non-blocking (prob p): release Q2 worker"| Q3NB["Q3 DB Pool (c3=8, K=inf, mu3=20/s)"]
    Q3NB -->|"ARRIVE (is_resume=True): never 503"| Q2
    Q2 -->|"Blocking (prob p): hold Q2 worker"| Q3B["Q3 DB Pool (c3=8, K=inf, mu3=20/s)"]
    Q3B -->|"BLOCKING_DB_RESUME: same held worker"| Q2
```

**Chính sách dung lượng `K` tại Q2 và chế độ xử lý:**
- **Đơn vị thống nhất:** toàn bộ thời gian trong mã nguồn dùng **giây (`s`)**, tốc độ dùng **`req/s`**; báo cáo và biểu đồ quy đổi sang **ms** và **`%`**.
- **Ngữ nghĩa `K`:** `K` đếm tổng số request đang được phục vụ (`n_busy`) cộng số request đang chờ (`n_waiting`) bên trong `Q2`. Chỉ request mới đến từ `Q1` mới bị kiểm tra `n_in_system >= K` để trả `HTTP 503` (`REQUEST_REJECT`).
- **`non-blocking`:** Khi worker xử lý xong 1 lượt và cần truy vấn DB (xác suất $p$), worker `Q2` được nhả ra ngay (`QueueStation.on_service_done`). Request vào `Q3` độc lập; khi DB hoàn tất, request quay lại `Q2` với `is_resume=True` và không bao giờ bị drop (với `resume_policy="hold"`, nếu `Q2` đang đầy $N_2 = K$, request resume chờ ở hàng ưu tiên `_held` bên ngoài để được nhận trước request mới ngay khi có chỗ trống).
- **`blocking`:** Khi cần truy vấn DB, `BlockingWorkerStationLP` giữ nguyên worker ở `Q2._in_service` (vẫn chiếm $1/c_2$ worker và $1/K$ sức chứa của `Q2`) trong suốt thời gian chờ và thực thi truy vấn tại `Q3` (vẫn mô phỏng đầy đủ $c_3 = 8$ kết nối và hàng chờ FCFS của `Q3`). Khi `Q3` hoàn tất (`BLOCKING_DB_RESUME`), request chạy tiếp lượt xử lý kế tiếp trên chính worker đang giữ cho đến khi hoàn tất (`1 - p`) mới giải phóng worker ở `Q2`.

---

## 2. Class Diagram

```mermaid
classDiagram
    class SimulationConfig {
        +str scenario_id
        +SimulationRates rates
        +SimulationCapacities capacities
        +float routing_p
        +WorkloadVariance variance
        +SimulationMode mode
        +float warmup_time
        +float simulation_time
        +List~int~ seeds
        +from_json_file(path) SimulationConfig
    }

    class SimulationResult {
        +str scenario_id
        +int seed
        +str mode
        +float response_time_mean
        +float response_time_p95
        +float waiting_time_mean
        +float throughput
        +float blocking_prob
        +float queue_length_mean
        +float waiting_queue_mean
        +List~StationResult~ stations
        +float littles_law_error
        +float flow_balance_error
    }

    class ExperimentBatchRunner {
        +runner_fn
        +int max_workers
        +str runner_name
        +execute_scenario(config, output_dir) Dict
    }

    class WebServerSim {
        +str mode
        +float lam_per_sec
        +Tuple mu_per_sec
        +Tuple capacities
        +float k2_max
        +float p_db
        +float cv_a
        +float cv_s
        +int seed
        +float warmup_sec
        +float duration_sec
        +WorkloadGenerator workload
        +MetricsCollector collector
        +run() MetricsReport
    }

    class QueueStation {
        +str station_id
        +float c
        +float K
        +str resume_policy
        +int n_waiting
        +int n_busy
        +int n_in_system
        +int n_held
        +arrive(req, timestamp, is_resume) bool
        +on_service_done(req, timestamp) None
        +snapshot() StationSnapshot
        +get_counts() Dict
    }

    class WorkloadGenerator {
        +WorkloadStream arrival_stream
        +WorkloadStream service_stream
        +WorkloadStream routing_stream
        +next_interarrival(lambda_rate, cv_a) float
        +next_service_time(mu, cv_s) float
        +should_query_database(p) bool
    }

    class MetricsCollector {
        +float warmup
        +float end_time
        +record(etype, req, station_id, timestamp, payload) None
        +finalize() MetricsReport
    }

    class MetricsReport {
        +Dict system
        +Dict per_station
        +Dict counts
        +Dict window
        +to_display_dict() Dict
    }

    class Request {
        +int request_id
        +float born_at
        +str current_station
        +Dict visit_counters
        +List~VisitRecord~ history
        +str outcome
        +float finished_at
        +record_arrival(station, now) VisitRecord
        +total_latency_s() float
        +total_latency_ms() float
    }

    class VisitRecord {
        +str station
        +int visit_no
        +float enter_q
        +float start_svc
        +float finish_svc
    }

    class QueueStationLP {
        +int lp_id
        +QueueStation station
        +handle_event(event) None
    }

    class BlockingWorkerStationLP {
        +int lp_id
        +QueueStation station
        +handle_event(event) None
    }

    class WorkloadSourceLP {
        +int lp_id
        +WorkloadGenerator workload
        +handle_event(event) None
    }

    ExperimentBatchRunner ..> SimulationConfig : reads
    ExperimentBatchRunner ..> SimulationResult : exports
    ExperimentBatchRunner --> WebServerSim : runs via network_runner
    WebServerSim *-- WorkloadGenerator : owns
    WebServerSim *-- MetricsCollector : owns
    WebServerSim o-- QueueStation : Q1 Q2 Q3
    WebServerSim ..> Request : tracks lifecycle
    Request *-- VisitRecord : history
    QueueStationLP *-- QueueStation : wraps
    BlockingWorkerStationLP *-- QueueStation : wraps
    WorkloadSourceLP --> WorkloadGenerator : samples
    MetricsCollector ..> MetricsReport : produces
```

#pragma once

// A few threads kept alive for the whole run, for work that only reads state
// nobody changes meanwhile (route searches on a copy of the live speeds).
// start(n, fn) hands out fn(0..n-1) to the threads and returns at once, so
// the simulation can carry on; wait() blocks until all are done. With one
// thread (or none) start() simply does the work before returning. Callers
// apply the results in a fixed order at a fixed time, so the simulation is
// the same whatever the number of threads.

#include <atomic>
#include <condition_variable>
#include <functional>
#include <mutex>
#include <thread>
#include <vector>

class WorkerPool {
public:
    explicit WorkerPool(int threads) {
        if (threads > 1)
            for (int i = 0; i < threads; ++i) workers_.emplace_back([this] { loop(); });
    }
    ~WorkerPool() {
        wait();
        { std::lock_guard<std::mutex> lk(m_); stop_ = true; ++generation_; }
        cv_.notify_all();
        for (auto& t : workers_) t.join();
    }

    void start(size_t n, std::function<void(size_t)> fn) {
        wait();
        if (n == 0) return;
        if (workers_.empty()) { for (size_t i = 0; i < n; ++i) fn(i); return; }
        {
            std::lock_guard<std::mutex> lk(m_);
            fn_ = std::move(fn); n_ = n; next_.store(0); busy_ = (int)workers_.size();
            ++generation_;
        }
        cv_.notify_all();
    }

    void wait() {
        std::unique_lock<std::mutex> lk(m_);
        doneCv_.wait(lk, [this] { return busy_ == 0; });
    }

private:
    void loop() {
        unsigned long long seen = 0;
        for (;;) {
            {
                std::unique_lock<std::mutex> lk(m_);
                cv_.wait(lk, [&] { return generation_ != seen; });
                seen = generation_;
                if (stop_) return;
            }
            for (size_t i; (i = next_.fetch_add(1)) < n_;) fn_(i);
            std::lock_guard<std::mutex> lk(m_);
            if (--busy_ == 0) doneCv_.notify_all();
        }
    }

    std::vector<std::thread> workers_;
    std::mutex m_;
    std::condition_variable cv_, doneCv_;
    unsigned long long generation_ = 0;
    bool stop_ = false;
    std::function<void(size_t)> fn_;
    size_t n_ = 0;
    std::atomic<size_t> next_{0};
    int busy_ = 0;
};

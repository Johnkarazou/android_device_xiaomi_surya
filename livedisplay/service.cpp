/*
 * Copyright (C) 2019-2025 The LineageOS Project
 * SPDX-License-Identifier: Apache-2.0
 */

#define LOG_TAG "vendor.lineage.livedisplay-service.surya"

#include <android-base/logging.h>
#include <android/binder_manager.h>
#include <android/binder_process.h>
#include <binder/ProcessState.h>
#include <livedisplay/sdm/PictureAdjustment.h>

#include "AdaptiveBacklight.h"
#include "SunlightEnhancement.h"

using ::aidl::vendor::lineage::livedisplay::AdaptiveBacklight;
using ::aidl::vendor::lineage::livedisplay::SunlightEnhancement;
using ::aidl::vendor::lineage::livedisplay::sdm::PictureAdjustment;
using ::aidl::vendor::lineage::livedisplay::sdm::SDMController;

template <typename T>
static bool registerService(const std::shared_ptr<T>& service) {
    std::string instance = std::string() + T::descriptor + "/default";
    return AServiceManager_addService(service->asBinder().get(), instance.c_str()) == STATUS_OK;
}

int main() {
    android::ProcessState::self()->setThreadPoolMaxThreadCount(1);
    android::ProcessState::self()->startThreadPool();

    std::shared_ptr<SDMController> controller = std::make_shared<SDMController>();

    if (!registerService(ndk::SharedRefBase::make<AdaptiveBacklight>())) {
        LOG(ERROR) << "Cannot register adaptive backlight HAL service.";
        return 1;
    }

    if (!registerService(ndk::SharedRefBase::make<PictureAdjustment>(controller))) {
        LOG(ERROR) << "Cannot register picture adjustment HAL service.";
        return 1;
    }

    if (!registerService(ndk::SharedRefBase::make<SunlightEnhancement>())) {
        LOG(ERROR) << "Cannot register sunlight enhancement HAL service.";
        return 1;
    }

    LOG(INFO) << "LiveDisplay HAL service is ready.";

    ABinderProcess_joinThreadPool();

    LOG(ERROR) << "LiveDisplay HAL service failed to join thread pool.";
    return 1;
}

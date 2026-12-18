import AVFoundation
import AudioToolbox
import CoreAudio
import CoreGraphics
import CoreMedia
import Foundation
import ScreenCaptureKit

// Interview Copilot Native macOS Audio Helper (macOS 14.2+)
// Strictly in-memory streaming: never persists raw audio to disk.

struct PermissionStatus: Codable {
    let microphone: String
    let system_audio: String
    let core_audio_tap_supported: Bool
    let macos_version: String
}

struct AudioDeviceItem: Codable {
    let id: String
    let name: String
    let kind: String // "microphone" | "system_audio" | "output"
    let channels: Int
    let sample_rate: Double
    let is_default: Bool
    let available: Bool
}

struct ErrorPayload: Codable {
    let type: String
    let source: String
    let code: String
    let message: String
}

func emitJSON<T: Encodable>(_ value: T) {
    let encoder = JSONEncoder()
    if let data = try? encoder.encode(value), let str = String(data: data, encoding: .utf8) {
        print(str)
        fflush(stdout)
    }
}

func emitError(source: String, code: String, message: String) {
    emitJSON(ErrorPayload(type: "error", source: source, code: code, message: message))
}

func micAuthStatusString() -> String {
    switch AVCaptureDevice.authorizationStatus(for: .audio) {
    case .authorized: return "authorized"
    case .denied: return "denied"
    case .restricted: return "restricted"
    case .notDetermined: return "not_determined"
    @unknown default: return "unknown"
    }
}

func isTapSupportedOS() -> Bool {
    ProcessInfo.processInfo.isOperatingSystemAtLeast(
        OperatingSystemVersion(majorVersion: 14, minorVersion: 2, patchVersion: 0)
    )
}

func systemAudioStatusString() -> String {
    if !isTapSupportedOS() {
        return "unsupported"
    }
    return CGPreflightScreenCaptureAccess() ? "authorized" : "prompt_or_settings"
}

func getDeviceStringProperty(_ deviceID: AudioObjectID, selector: AudioObjectPropertySelector) -> String? {
    var address = AudioObjectPropertyAddress(
        mSelector: selector,
        mScope: kAudioObjectPropertyScopeGlobal,
        mElement: kAudioObjectPropertyElementMain
    )
    var cfStr: Unmanaged<CFString>?
    var size = UInt32(MemoryLayout<Unmanaged<CFString>?>.size)
    let status = AudioObjectGetPropertyData(deviceID, &address, 0, nil, &size, &cfStr)
    guard status == noErr, let str = cfStr?.takeRetainedValue() else { return nil }
    return str as String
}

func getTapStreamFormat(_ tapID: AudioObjectID) -> AudioStreamBasicDescription? {
    var address = AudioObjectPropertyAddress(
        mSelector: kAudioTapPropertyFormat,
        mScope: kAudioObjectPropertyScopeGlobal,
        mElement: kAudioObjectPropertyElementMain
    )
    var asbd = AudioStreamBasicDescription()
    var size = UInt32(MemoryLayout<AudioStreamBasicDescription>.size)
    if AudioObjectGetPropertyData(tapID, &address, 0, nil, &size, &asbd) == noErr {
        return asbd
    }
    return nil
}

func getDeviceChannelCount(_ deviceID: AudioDeviceID, scope: AudioObjectPropertyScope) -> Int {
    var address = AudioObjectPropertyAddress(
        mSelector: kAudioDevicePropertyStreamConfiguration,
        mScope: scope,
        mElement: kAudioObjectPropertyElementMain
    )
    var size: UInt32 = 0
    guard AudioObjectGetPropertyDataSize(deviceID, &address, 0, nil, &size) == noErr, size > 0 else {
        return 0
    }
    let raw = UnsafeMutableRawPointer.allocate(byteCount: Int(size), alignment: MemoryLayout<AudioBufferList>.alignment)
    defer { raw.deallocate() }
    guard AudioObjectGetPropertyData(deviceID, &address, 0, nil, &size, raw) == noErr else {
        return 0
    }
    let abl = raw.assumingMemoryBound(to: AudioBufferList.self)
    let buffers = UnsafeMutableAudioBufferListPointer(abl)
    return buffers.reduce(0) { $0 + Int($1.mNumberChannels) }
}

func getDeviceSampleRate(_ deviceID: AudioDeviceID) -> Double {
    var address = AudioObjectPropertyAddress(
        mSelector: kAudioDevicePropertyNominalSampleRate,
        mScope: kAudioObjectPropertyScopeGlobal,
        mElement: kAudioObjectPropertyElementMain
    )
    var rate: Float64 = 48000.0
    var size = UInt32(MemoryLayout<Float64>.size)
    if AudioObjectGetPropertyData(deviceID, &address, 0, nil, &size, &rate) == noErr {
        return rate
    }
    return 48000.0
}

func getDefaultDeviceID(selector: AudioObjectPropertySelector) -> AudioDeviceID {
    var address = AudioObjectPropertyAddress(
        mSelector: selector,
        mScope: kAudioObjectPropertyScopeGlobal,
        mElement: kAudioObjectPropertyElementMain
    )
    var devID = AudioDeviceID(kAudioObjectUnknown)
    var size = UInt32(MemoryLayout<AudioDeviceID>.size)
    _ = AudioObjectGetPropertyData(AudioObjectID(kAudioObjectSystemObject), &address, 0, nil, &size, &devID)
    return devID
}

func listAllDevices() -> [AudioDeviceItem] {
    var items: [AudioDeviceItem] = []

    if isTapSupportedOS() {
        items.append(
            AudioDeviceItem(
                id: "macos-process-tap",
                name: "macOS System Audio (CoreAudio Process Tap)",
                kind: "system_audio",
                channels: 2,
                sample_rate: 48000.0,
                is_default: true,
                available: true
            )
        )
        items.append(
            AudioDeviceItem(
                id: "macos-screencapture-audio",
                name: "macOS System Audio (ScreenCaptureKit)",
                kind: "system_audio",
                channels: 2,
                sample_rate: 48000.0,
                is_default: false,
                available: true
            )
        )
    }

    var address = AudioObjectPropertyAddress(
        mSelector: kAudioHardwarePropertyDevices,
        mScope: kAudioObjectPropertyScopeGlobal,
        mElement: kAudioObjectPropertyElementMain
    )
    var size: UInt32 = 0
    guard AudioObjectGetPropertyDataSize(AudioObjectID(kAudioObjectSystemObject), &address, 0, nil, &size) == noErr else {
        return items
    }
    let count = Int(size) / MemoryLayout<AudioDeviceID>.size
    var deviceIDs = [AudioDeviceID](repeating: 0, count: count)
    guard AudioObjectGetPropertyData(AudioObjectID(kAudioObjectSystemObject), &address, 0, nil, &size, &deviceIDs) == noErr else {
        return items
    }

    let defaultIn = getDefaultDeviceID(selector: kAudioHardwarePropertyDefaultInputDevice)
    for devID in deviceIDs {
        let name = getDeviceStringProperty(devID, selector: kAudioObjectPropertyName) ?? "Audio Device \(devID)"
        let uid = getDeviceStringProperty(devID, selector: kAudioDevicePropertyDeviceUID) ?? String(devID)
        let inCh = getDeviceChannelCount(devID, scope: kAudioDevicePropertyScopeInput)
        let sr = getDeviceSampleRate(devID)
        if inCh > 0 {
            let lower = name.lowercased()
            let isLoopback = lower.contains("blackhole") || lower.contains("loopback") || lower.contains("soundflower")
            items.append(
                AudioDeviceItem(
                    id: uid,
                    name: name,
                    kind: isLoopback ? "system_audio" : "microphone",
                    channels: inCh,
                    sample_rate: sr,
                    is_default: devID == defaultIn,
                    available: true
                )
            )
        }
    }
    return items
}

func emitAudioFrame(source: String, pcmData: Data, sampleRate: Int = 16000) {
    let tsMs = Int64(Date().timeIntervalSince1970 * 1000)
    let b64 = pcmData.base64EncodedString()
    let line = "{\"type\":\"audio\",\"source\":\"\(source)\",\"timestamp_ms\":\(tsMs),\"sample_rate\":\(sampleRate),\"channels\":1,\"pcm_b64\":\"\(b64)\"}"
    print(line)
    fflush(stdout)
}

func monoSamplesTo16kPCM16(mono: [Float], inputRate: Double) -> Data {
    let frameCount = mono.count
    guard frameCount > 0, inputRate > 0 else { return Data() }
    let outCount = max(1, Int((Double(frameCount) * 16000.0 / inputRate).rounded()))
    var pcm16 = [Int16](repeating: 0, count: outCount)
    for i in 0..<outCount {
        let srcPos = Double(i) * (Double(frameCount) / Double(outCount))
        let idx = min(frameCount - 1, Int(srcPos))
        let sample = max(-1.0, min(1.0, mono[idx]))
        pcm16[i] = Int16(sample * 32767.0)
    }
    return pcm16.withUnsafeBufferPointer { Data(buffer: $0) }
}

func audioBufferListTo16kMonoPCM16(_ abl: UnsafeMutableAudioBufferListPointer, inputRate: Double) -> Data {
    guard !abl.isEmpty else { return Data() }
    if abl.count == 1 {
        guard let first = abl.first, let mData = first.mData else { return Data() }
        let ch = max(1, Int(first.mNumberChannels))
        let floatCount = Int(first.mDataByteSize) / MemoryLayout<Float>.size
        let frameCount = floatCount / ch
        guard frameCount > 0 else { return Data() }
        let ptr = mData.assumingMemoryBound(to: Float.self)
        var mono = [Float](repeating: 0, count: frameCount)
        for i in 0..<frameCount {
            var sum: Float = 0
            for c in 0..<ch {
                sum += ptr[i * ch + c]
            }
            mono[i] = sum / Float(ch)
        }
        return monoSamplesTo16kPCM16(mono: mono, inputRate: inputRate)
    } else {
        // Non-interleaved multi-buffer channels
        guard let first = abl.first else { return Data() }
        let frameCount = Int(first.mDataByteSize) / MemoryLayout<Float>.size
        guard frameCount > 0 else { return Data() }
        var mono = [Float](repeating: 0, count: frameCount)
        var validBuffers: Float = 0
        for buf in abl {
            guard let mData = buf.mData else { continue }
            let count = min(frameCount, Int(buf.mDataByteSize) / MemoryLayout<Float>.size)
            let ptr = mData.assumingMemoryBound(to: Float.self)
            for i in 0..<count {
                mono[i] += ptr[i]
            }
            validBuffers += 1
        }
        if validBuffers > 1 {
            for i in 0..<frameCount {
                mono[i] /= validBuffers
            }
        }
        return monoSamplesTo16kPCM16(mono: mono, inputRate: inputRate)
    }
}

func captureMicrophone() {
    var status = AVCaptureDevice.authorizationStatus(for: .audio)
    if status == .notDetermined {
        let sem = DispatchSemaphore(value: 0)
        AVCaptureDevice.requestAccess(for: .audio) { _ in
            sem.signal()
        }
        sem.wait()
        status = AVCaptureDevice.authorizationStatus(for: .audio)
    }
    guard status == .authorized else {
        emitError(
            source: "microphone",
            code: "PERMISSION_DENIED",
            message: "Microphone permission is '\(micAuthStatusString())'. Grant Microphone access in System Settings -> Privacy & Security -> Microphone."
        )
        exit(2)
    }

    let engine = AVAudioEngine()
    let inputNode = engine.inputNode
    let inputFormat = inputNode.outputFormat(forBus: 0)
    guard inputFormat.sampleRate > 0, inputFormat.channelCount > 0 else {
        emitError(source: "microphone", code: "DEVICE_UNAVAILABLE", message: "No active microphone input format found.")
        exit(3)
    }

    let targetFormat = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: 16000, channels: 1, interleaved: true)!
    guard let converter = AVAudioConverter(from: inputFormat, to: targetFormat) else {
        emitError(source: "microphone", code: "CONVERTER_ERROR", message: "Unable to initialize 16kHz PCM converter.")
        exit(4)
    }

    inputNode.installTap(onBus: 0, bufferSize: 1600, format: inputFormat) { buffer, _ in
        let capacity = AVAudioFrameCount(Double(buffer.frameLength) * (16000.0 / inputFormat.sampleRate)) + 64
        guard let converted = AVAudioPCMBuffer(pcmFormat: targetFormat, frameCapacity: capacity) else { return }
        var error: NSError?
        var consumed = false
        converter.convert(to: converted, error: &error) { _, outStatus in
            if consumed {
                outStatus.pointee = .noDataNow
                return nil
            }
            consumed = true
            outStatus.pointee = .haveData
            return buffer
        }
        if error == nil, let chData = converted.int16ChannelData, converted.frameLength > 0 {
            let byteCount = Int(converted.frameLength) * MemoryLayout<Int16>.size
            let data = Data(bytes: chData[0], count: byteCount)
            emitAudioFrame(source: "microphone", pcmData: data, sampleRate: 16000)
        }
    }

    do {
        try engine.start()
        emitJSON(["type": "ready", "source": "microphone", "sample_rate": "16000"])
        RunLoop.main.run()
    } catch {
        emitError(source: "microphone", code: "CAPTURE_START_FAILED", message: error.localizedDescription)
        exit(5)
    }
}

@available(macOS 14.2, *)
func captureSystemAudioTap() {
    let defaultOutID = getDefaultDeviceID(selector: kAudioHardwarePropertyDefaultOutputDevice)
    let outputUID = getDeviceStringProperty(defaultOutID, selector: kAudioDevicePropertyDeviceUID)

    let tapDescription = CATapDescription(stereoGlobalTapButExcludeProcesses: [])
    tapDescription.name = "InterviewCopilotSystemTap"
    tapDescription.uuid = UUID()
    tapDescription.isPrivate = true
    tapDescription.muteBehavior = .unmuted

    var tapID = AudioObjectID(kAudioObjectUnknown)
    let tapStatus = AudioHardwareCreateProcessTap(tapDescription, &tapID)
    guard tapStatus == noErr, tapID != kAudioObjectUnknown else {
        emitError(
            source: "system_audio",
            code: "PERMISSION_DENIED",
            message: "CoreAudio process tap failed (OSStatus \(tapStatus)). Grant 'System Audio Recording Only' in Privacy & Security -> Screen & System Audio Recording, or switch System Audio Source to ScreenCaptureKit in Settings."
        )
        exit(2)
    }

    let tapUID = getDeviceStringProperty(tapID, selector: kAudioTapPropertyUID) ?? tapDescription.uuid.uuidString
    let tapFormat = getTapStreamFormat(tapID)
    let sampleRate = (tapFormat?.mSampleRate ?? 0) > 0 ? tapFormat!.mSampleRate : getDeviceSampleRate(defaultOutID)

    var aggDesc: [String: Any] = [
        kAudioAggregateDeviceNameKey: "InterviewCopilotTapAggregate",
        kAudioAggregateDeviceUIDKey: UUID().uuidString,
        kAudioAggregateDeviceIsPrivateKey: true,
        kAudioAggregateDeviceIsStackedKey: false,
        kAudioAggregateDeviceTapAutoStartKey: false,
        kAudioAggregateDeviceTapListKey: [
            [
                kAudioSubTapDriftCompensationKey: true,
                kAudioSubTapUIDKey: tapUID,
            ]
        ],
    ]
    if let outUID = outputUID, !outUID.isEmpty {
        aggDesc[kAudioAggregateDeviceMainSubDeviceKey] = outUID
        aggDesc[kAudioAggregateDeviceClockDeviceKey] = outUID
        aggDesc[kAudioAggregateDeviceSubDeviceListKey] = [[kAudioSubDeviceUIDKey: outUID]]
    }

    var aggregateID = AudioObjectID(kAudioObjectUnknown)
    let aggStatus = AudioHardwareCreateAggregateDevice(aggDesc as CFDictionary, &aggregateID)
    guard aggStatus == noErr, aggregateID != kAudioObjectUnknown else {
        AudioHardwareDestroyProcessTap(tapID)
        emitError(
            source: "system_audio",
            code: "AGGREGATE_CREATE_FAILED",
            message: "Aggregate device creation failed with OSStatus \(aggStatus)."
        )
        exit(7)
    }

    let aggSampleRate = getDeviceSampleRate(aggregateID) > 0 ? getDeviceSampleRate(aggregateID) : sampleRate
    var ioProcID: AudioDeviceIOProcID?
    let procStatus = AudioDeviceCreateIOProcIDWithBlock(&ioProcID, aggregateID, nil) { _, inInputData, _, _, _ in
        let abl = UnsafeMutableAudioBufferListPointer(UnsafeMutablePointer(mutating: inInputData))
        let pcmData = audioBufferListTo16kMonoPCM16(abl, inputRate: aggSampleRate)
        if !pcmData.isEmpty {
            emitAudioFrame(source: "system_audio", pcmData: pcmData, sampleRate: 16000)
        }
    }

    guard procStatus == noErr, let activeProc = ioProcID else {
        AudioHardwareDestroyAggregateDevice(aggregateID)
        AudioHardwareDestroyProcessTap(tapID)
        emitError(source: "system_audio", code: "IOPROC_FAILED", message: "AudioDeviceCreateIOProcIDWithBlock failed (\(procStatus)).")
        exit(8)
    }

    let startStatus = AudioDeviceStart(aggregateID, activeProc)
    guard startStatus == noErr else {
        AudioDeviceDestroyIOProcID(aggregateID, activeProc)
        AudioHardwareDestroyAggregateDevice(aggregateID)
        AudioHardwareDestroyProcessTap(tapID)
        emitError(
            source: "system_audio",
            code: "PERMISSION_DENIED",
            message: "AudioDeviceStart failed (OSStatus \(startStatus)). Grant 'System Audio Recording Only' in System Settings -> Privacy & Security -> Screen & System Audio Recording."
        )
        exit(9)
    }

    emitJSON([
        "type": "ready",
        "source": "system_audio",
        "backend": "coreaudio_tap",
        "sample_rate": String(Int(aggSampleRate)),
    ])
    RunLoop.main.run()
}

@available(macOS 14.2, *)
final class ScreenCaptureAudioDelegate: NSObject, SCStreamOutput, SCStreamDelegate {
    private let queue = DispatchQueue(label: "com.interviewcopilot.sck.audio")
    private var stream: SCStream?

    func start() async {
        do {
            let content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: false)
            guard let display = content.displays.first else {
                emitError(source: "system_audio", code: "DEVICE_UNAVAILABLE", message: "No display available for ScreenCaptureKit audio stream.")
                exit(3)
            }
            let filter = SCContentFilter(display: display, excludingWindows: [])
            let config = SCStreamConfiguration()
            config.capturesAudio = true
            config.excludesCurrentProcessAudio = true
            config.sampleRate = 48000
            config.channelCount = 2
            // Minimal dummy video configuration required by SCStream; frames are discarded.
            config.width = 2
            config.height = 2
            config.minimumFrameInterval = CMTime(value: 1, timescale: 1)

            let scStream = SCStream(filter: filter, configuration: config, delegate: self)
            try scStream.addStreamOutput(self, type: .audio, sampleHandlerQueue: queue)
            try await scStream.startCapture()
            self.stream = scStream
            emitJSON(["type": "ready", "source": "system_audio", "backend": "screencapturekit", "sample_rate": "48000"])
        } catch {
            emitError(
                source: "system_audio",
                code: "PERMISSION_DENIED",
                message: "ScreenCaptureKit audio failed: \(error.localizedDescription). Enable Screen & System Audio Recording in System Settings."
            )
            exit(2)
        }
    }

    func stream(_ stream: SCStream, didOutputSampleBuffer sampleBuffer: CMSampleBuffer, of type: SCStreamOutputType) {
        guard type == .audio, CMSampleBufferDataIsReady(sampleBuffer) else { return }
        guard let formatDesc = CMSampleBufferGetFormatDescription(sampleBuffer),
              let asbd = CMAudioFormatDescriptionGetStreamBasicDescription(formatDesc)?.pointee else { return }

        var blockBuffer: CMBlockBuffer?
        var neededSize = 0
        CMSampleBufferGetAudioBufferListWithRetainedBlockBuffer(
            sampleBuffer,
            bufferListSizeNeededOut: &neededSize,
            bufferListOut: nil,
            bufferListSize: 0,
            blockBufferAllocator: nil,
            blockBufferMemoryAllocator: nil,
            flags: 0,
            blockBufferOut: &blockBuffer
        )
        guard neededSize > 0 else { return }
        let raw = UnsafeMutableRawPointer.allocate(byteCount: neededSize, alignment: MemoryLayout<AudioBufferList>.alignment)
        defer { raw.deallocate() }
        let ablPtr = raw.assumingMemoryBound(to: AudioBufferList.self)
        let status = CMSampleBufferGetAudioBufferListWithRetainedBlockBuffer(
            sampleBuffer,
            bufferListSizeNeededOut: nil,
            bufferListOut: ablPtr,
            bufferListSize: neededSize,
            blockBufferAllocator: nil,
            blockBufferMemoryAllocator: nil,
            flags: kCMSampleBufferFlag_AudioBufferList_Assure16ByteAlignment,
            blockBufferOut: &blockBuffer
        )
        guard status == noErr else { return }
        let abl = UnsafeMutableAudioBufferListPointer(ablPtr)
        let pcmData = audioBufferListTo16kMonoPCM16(abl, inputRate: asbd.mSampleRate)
        if !pcmData.isEmpty {
            emitAudioFrame(source: "system_audio", pcmData: pcmData, sampleRate: 16000)
        }
    }

    func stream(_ stream: SCStream, didStopWithError error: Error) {
        emitError(source: "system_audio", code: "STREAM_STOPPED", message: error.localizedDescription)
        exit(11)
    }
}

let args = CommandLine.arguments
let cmd = args.count > 1 ? args[1] : "permissions"

switch cmd {
case "permissions":
    let ver = ProcessInfo.processInfo.operatingSystemVersionString
    emitJSON(
        PermissionStatus(
            microphone: micAuthStatusString(),
            system_audio: systemAudioStatusString(),
            core_audio_tap_supported: isTapSupportedOS(),
            macos_version: ver
        )
    )
case "request-permission":
    let kind = args.count > 2 ? args[2] : "mic"
    if kind == "mic" {
        let sem = DispatchSemaphore(value: 0)
        var granted = false
        AVCaptureDevice.requestAccess(for: .audio) { ok in
            granted = ok
            sem.signal()
        }
        sem.wait()
        emitJSON(["kind": "microphone", "granted": granted ? "true" : "false", "status": micAuthStatusString()])
    } else {
        let ok = CGRequestScreenCaptureAccess()
        emitJSON(["kind": "system_audio", "granted": ok ? "true" : "false", "status": systemAudioStatusString()])
    }
case "devices":
    emitJSON(listAllDevices())
case "capture":
    var source = "microphone"
    var deviceId = ""
    if let idx = args.firstIndex(of: "--source"), idx + 1 < args.count {
        source = args[idx + 1]
    }
    if let dIdx = args.firstIndex(of: "--device"), dIdx + 1 < args.count {
        deviceId = args[dIdx + 1]
    }
    if source == "system_audio" || source == "system" {
        if #available(macOS 14.2, *) {
            if deviceId == "macos-screencapture-audio" {
                let delegate = ScreenCaptureAudioDelegate()
                Task { await delegate.start() }
                RunLoop.main.run()
            } else {
                captureSystemAudioTap()
            }
        } else {
            emitError(
                source: "system_audio",
                code: "OS_UNSUPPORTED",
                message: "macOS 14.2+ is required for system-audio capture."
            )
            exit(10)
        }
    } else {
        captureMicrophone()
    }
default:
    emitError(source: "pipeline", code: "UNKNOWN_COMMAND", message: "Unknown command: \(cmd)")
    exit(1)
}

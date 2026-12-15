export async function loadImportCandidates(sendRequest, data, verifyLatestSnapshot = false) {
    const response = await sendRequest(data)

    if (!verifyLatestSnapshot) {
        return response
    }

    // The first request can overlap the last filesystem writes from a download
    // or copy. A second sequential scan is equivalent to the user's refresh.
    return sendRequest(data)
}

export function shouldShowPretestLoading(skipPretests) {
    return !skipPretests
}

export function getDownloadedImportSelection(downloadPath, skipPretestsCheckbox) {
    return {
        downloadPath,
        skipPretests: skipPretestsCheckbox.checked,
    }
}

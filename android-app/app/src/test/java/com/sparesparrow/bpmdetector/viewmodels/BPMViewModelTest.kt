package com.sparesparrow.bpmdetector.viewmodels

import android.app.Application
import android.content.Context
import android.content.SharedPreferences
import android.net.ConnectivityManager
import android.net.wifi.WifiManager
import androidx.arch.core.executor.testing.InstantTaskExecutorRule
import androidx.lifecycle.MutableLiveData
import com.sparesparrow.bpmdetector.models.BPMData
import com.sparesparrow.bpmdetector.services.BPMService
import com.sparesparrow.bpmdetector.services.ConnectionStatus
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.*
import org.junit.*
import org.junit.rules.TestWatcher
import org.junit.runner.Description
import android.net.NetworkRequest
import org.mockito.Mock
import org.mockito.MockedConstruction
import org.mockito.Mockito.*
import org.mockito.MockitoAnnotations

/**
 * The ViewModel registers a network callback in its constructor. In a JVM unit test
 * NetworkRequest.Builder is an android.jar stub whose methods return null, so the builders
 * created during a test are mocks that return themselves (mockConstruction, inline mock maker).
 */
@ExperimentalCoroutinesApi
class BPMViewModelTest {

    @get:Rule
    val instantExecutorRule = InstantTaskExecutorRule()

    @get:Rule
    val mainDispatcherRule = MainDispatcherRule()

    @Mock
    private lateinit var mockApplication: Application

    @Mock
    private lateinit var mockSharedPreferences: SharedPreferences

    @Mock
    private lateinit var mockEditor: SharedPreferences.Editor

    @Mock
    private lateinit var mockConnectivityManager: ConnectivityManager

    @Mock
    private lateinit var mockWifiManager: WifiManager

    @Mock
    private lateinit var mockBPMService: BPMService

    private lateinit var viewModel: BPMViewModel
    private lateinit var requestBuilders: MockedConstruction<NetworkRequest.Builder>
    private lateinit var serviceBpmData: MutableLiveData<BPMData>
    private lateinit var serviceConnectionStatus: MutableLiveData<ConnectionStatus>

    @Before
    fun setUp() {
        MockitoAnnotations.openMocks(this)

        requestBuilders = mockConstruction(NetworkRequest.Builder::class.java) { builder, _ ->
            `when`(builder.addCapability(anyInt())).thenReturn(builder)
            `when`(builder.addTransportType(anyInt())).thenReturn(builder)
            `when`(builder.build()).thenReturn(mock(NetworkRequest::class.java))
        }

        // Application mocks
        `when`(mockApplication.getSharedPreferences(anyString(), anyInt())).thenReturn(mockSharedPreferences)
        `when`(mockApplication.getSystemService(Context.CONNECTIVITY_SERVICE)).thenReturn(mockConnectivityManager)
        `when`(mockApplication.getSystemService(Context.WIFI_SERVICE)).thenReturn(mockWifiManager)
        `when`(mockApplication.applicationContext).thenReturn(mockApplication)
        `when`(mockWifiManager.isWifiEnabled).thenReturn(true)

        // Preferences: saveSettings() chains edit().putX().apply()
        `when`(mockSharedPreferences.getString(anyString(), any())).thenAnswer { it.arguments[1] }
        `when`(mockSharedPreferences.getLong(anyString(), anyLong())).thenAnswer { it.arguments[1] }
        `when`(mockSharedPreferences.edit()).thenReturn(mockEditor)
        `when`(mockEditor.putString(anyString(), any())).thenReturn(mockEditor)
        `when`(mockEditor.putLong(anyString(), anyLong())).thenReturn(mockEditor)

        // Service LiveData: real objects, so observers can be checked directly
        serviceBpmData = MutableLiveData()
        serviceConnectionStatus = MutableLiveData()
        `when`(mockBPMService.bpmData).thenReturn(serviceBpmData)
        `when`(mockBPMService.connectionStatus).thenReturn(serviceConnectionStatus)

        viewModel = BPMViewModel(mockApplication)
    }

    @Test
    fun `init should register a WiFi network callback`() {
        verify(mockConnectivityManager).registerNetworkCallback(
            any(NetworkRequest::class.java), any(ConnectivityManager.NetworkCallback::class.java)
        )
    }

    @After
    fun tearDown() {
        if (::viewModel.isInitialized) viewModel.clearBPMService()
        if (::requestBuilders.isInitialized) requestBuilders.close()
    }

    @Test
    fun `initial state should have loading BPM data`() {
        // Given - ViewModel is created

        // When - Check initial state
        val bpmData = viewModel.bpmDataFlow.value

        // Then - Should be the loading state from BPMData.createLoading()
        Assert.assertNotNull(bpmData)
        Assert.assertEquals("connecting", bpmData?.status)
        Assert.assertEquals(0.0f, bpmData?.bpm ?: -1f)
    }

    @Test
    fun `setBPMService should observe service LiveData`() {
        // Given
        `when`(mockBPMService.isPolling()).thenReturn(true)
        `when`(mockBPMService.getServerIp()).thenReturn("192.168.1.100")

        // When
        viewModel.setBPMService(mockBPMService)

        // Then
        Assert.assertEquals(true, viewModel.isServiceRunning.value)
        Assert.assertEquals("192.168.1.100", viewModel.serverIp.value)
        Assert.assertTrue(serviceBpmData.hasObservers())
        Assert.assertTrue(serviceConnectionStatus.hasObservers())

        // Data from the service reaches the ViewModel
        serviceBpmData.value = BPMData(bpm = 128f, status = "detecting")
        Assert.assertEquals(128f, viewModel.bpmDataFlow.value?.bpm)
    }

    @Test
    fun `clearBPMService should remove observers and reset state`() {
        // Given
        `when`(mockBPMService.isPolling()).thenReturn(true)
        `when`(mockBPMService.getServerIp()).thenReturn("192.168.4.1")
        viewModel.setBPMService(mockBPMService)

        // When
        viewModel.clearBPMService()

        // Then
        Assert.assertEquals(false, viewModel.isServiceRunning.value)
        Assert.assertFalse(serviceBpmData.hasObservers())
        Assert.assertFalse(serviceConnectionStatus.hasObservers())
    }

    @Test
    fun `updateServerIp should update both ViewModel and service`() {
        // Given
        `when`(mockBPMService.isPolling()).thenReturn(false)
        `when`(mockBPMService.getServerIp()).thenReturn("192.168.1.100")
        viewModel.setBPMService(mockBPMService)

        // When
        viewModel.updateServerIp("192.168.1.200")

        // Then
        Assert.assertEquals("192.168.1.200", viewModel.serverIp.value)
        verify(mockBPMService).setServerIp("192.168.1.200")
        verify(mockEditor).putString("server_ip", "192.168.1.200")
    }

    @Test
    fun `updatePollingInterval should clamp values and update service`() {
        // Given
        `when`(mockBPMService.isPolling()).thenReturn(false)
        `when`(mockBPMService.getServerIp()).thenReturn("192.168.4.1")
        viewModel.setBPMService(mockBPMService)

        // When / Then - too low is clamped to the minimum
        viewModel.updatePollingInterval(50L)
        Assert.assertEquals(100L, viewModel.pollingInterval.value)

        // When / Then - too high is clamped to the maximum
        viewModel.updatePollingInterval(3000L)
        Assert.assertEquals(2000L, viewModel.pollingInterval.value)

        // When / Then - a valid value is kept
        viewModel.updatePollingInterval(750L)
        Assert.assertEquals(750L, viewModel.pollingInterval.value)

        verify(mockBPMService).setPollingInterval(100L)
        verify(mockBPMService).setPollingInterval(2000L)
        verify(mockBPMService).setPollingInterval(750L)
    }

    @Test
    fun `getFormattedBpm should return formatted string or dash when null`() {
        // Given - Initial loading state (bpm = 0)
        Assert.assertEquals("--", viewModel.getFormattedBpm())

        // When - a reading arrives from the service
        `when`(mockBPMService.getServerIp()).thenReturn("192.168.4.1")
        viewModel.setBPMService(mockBPMService)
        serviceBpmData.value = BPMData(bpm = 120.5f, status = "detecting")

        // Then
        Assert.assertEquals("%.1f".format(120.5f), viewModel.getFormattedBpm())
    }

    @Test
    fun `getConfidencePercentage should return percentage or zero when null`() {
        // Given - Initial loading state
        Assert.assertEquals(0, viewModel.getConfidencePercentage())

        // When
        `when`(mockBPMService.getServerIp()).thenReturn("192.168.4.1")
        viewModel.setBPMService(mockBPMService)
        serviceBpmData.value = BPMData(bpm = 120f, confidence = 0.87f, status = "detecting")

        // Then
        Assert.assertEquals(87, viewModel.getConfidencePercentage())
    }

    @Test
    fun `getStatusDescription should describe the loading state as connecting`() {
        // Given - Initial loading state (status "connecting")

        // When
        val status = viewModel.getStatusDescription()

        // Then
        Assert.assertEquals("Connecting...", status)
    }

    @Test
    fun `getConnectionStatusDescription should handle all connection states`() {
        // Given
        `when`(mockBPMService.isPolling()).thenReturn(false)
        `when`(mockBPMService.getServerIp()).thenReturn("192.168.4.1")
        viewModel.setBPMService(mockBPMService)

        val expected = mapOf(
            ConnectionStatus.CONNECTED to "Connected",
            ConnectionStatus.CONNECTING to "Connecting...",
            ConnectionStatus.SEARCHING to "Searching for device...",
            ConnectionStatus.DISCONNECTED to "Disconnected",
            ConnectionStatus.ERROR to "Connection Error"
        )
        for ((state, text) in expected) {
            // When
            serviceConnectionStatus.value = state

            // Then
            Assert.assertEquals(text, viewModel.getConnectionStatusDescription())
        }
    }

    @Test
    fun `startMonitoring and stopMonitoring should call service methods`() {
        // Given
        `when`(mockBPMService.isPolling()).thenReturn(false)
        `when`(mockBPMService.getServerIp()).thenReturn("192.168.4.1")
        viewModel.setBPMService(mockBPMService)

        // When
        viewModel.startMonitoring()
        Assert.assertEquals(true, viewModel.isServiceRunning.value)
        viewModel.stopMonitoring()

        // Then
        verify(mockBPMService).startPolling()
        verify(mockBPMService).stopPolling()
        Assert.assertEquals(false, viewModel.isServiceRunning.value)
    }
}

// Test rule for coroutines
@ExperimentalCoroutinesApi
class MainDispatcherRule(
    private val testDispatcher: TestDispatcher = UnconfinedTestDispatcher()
) : TestWatcher() {

    override fun starting(description: Description) {
        Dispatchers.setMain(testDispatcher)
    }

    override fun finished(description: Description) {
        Dispatchers.resetMain()
    }
}

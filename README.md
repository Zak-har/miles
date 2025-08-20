# miles: Cross-Chain Bridge Event Listener Simulation

This repository contains a comprehensive Python-based simulation of an event listener component for a cross-chain bridge. This script is designed to act as an off-chain relayer or validator node, responsible for monitoring events on a source blockchain and simulating the corresponding actions on a destination chain.

## Concept

A cross-chain bridge allows users to transfer assets or data from one blockchain (e.g., Ethereum) to another (e.g., Polygon). A common architecture for such bridges involves a set of smart contracts and off-chain services.

1.  **Lock/Burn on Source Chain**: A user deposits assets into a bridge smart contract on the source chain. This action emits an event (e.g., `DepositMade`).
2.  **Off-Chain Listening**: A network of independent listeners (often called relayers or validators) constantly monitors the bridge contract for these events.
3.  **Validation & Consensus**: The listeners validate the event (e.g., wait for sufficient block confirmations to avoid chain re-organizations) and reach a consensus that the event is legitimate.
4.  **Mint/Unlock on Destination Chain**: Once validated, the listeners trigger an action on the destination chain's bridge contract to mint a corresponding wrapped asset or unlock pre-existing liquidity for the user.

This `miles` script simulates the critical role of the **Off-Chain Listener** (Step 2 and a simulated Step 3 & 4).

## Code Architecture

The script is designed with a modular, object-oriented architecture to separate concerns and enhance maintainability. This structure mirrors how a production-grade service would be built.

```
script.py (main execution)
└── BridgeEventListenerService (Orchestrator)
    ├── ConfigManager (Handles .env configuration)
    ├── BlockchainConnector (Manages Web3 connection for a single chain)
    │   └── (Used for both Source & Destination chains)
    ├── ContractEventHandler (Fetches events from the source chain contract)
    └── TransactionProcessor (Simulates validation and execution on the destination chain)
```

-   **`ConfigManager`**: A dedicated class to load, validate, and provide access to configuration from a `.env` file. This prevents hardcoding sensitive data like RPC URLs.
-   **`BlockchainConnector`**: A reusable class that encapsulates all `web3.py` connection logic for a single blockchain. The main service instantiates two of these: one for the source chain and one for the destination chain.
-   **`CrossChainTransaction`**: A simple data class that represents a parsed event, making it easy to pass transaction data between components.
-   **`ContractEventHandler`**: Responsible for the core task of interacting with the source chain's smart contract. It uses a `BlockchainConnector` instance to fetch event logs in a specified block range.
-   **`TransactionProcessor`**: Simulates the work that happens *after* an event is detected. This includes checking for block confirmations (a crucial security step) and then simulating the final mint/unlock action on the destination chain.
-   **`BridgeEventListenerService`**: The main class that orchestrates the entire process. It initializes all other components, manages the main application loop, and handles state (i.e., the last block number it has processed) to ensure continuity and prevent processing the same event twice. It persists this state to a `service_state.json` file.

## How it Works

The service follows a robust, continuous polling mechanism:

1.  **Initialization**: The `BridgeEventListenerService` starts up, loads its configuration from `.env`, and attempts to load its last known state from `service_state.json`. If no state file exists, it starts from the `START_BLOCK` defined in the configuration.

2.  **Connection**: It establishes connections to both the source and destination chain RPC endpoints using the `BlockchainConnector`.

3.  **Polling Loop**: The service enters an infinite loop where it:
    a.  Fetches the latest block number on the source chain.
    b.  Determines the block range to scan (from `last_processed_block + 1` to `latest_block`, processed in chunks to respect RPC provider limits).
    c.  Calls the `ContractEventHandler` to query the source bridge contract for `DepositMade` events within that range.

4.  **Event Parsing**: For each raw event log returned, it creates a structured `CrossChainTransaction` object.

5.  **Transaction Processing**: Each `CrossChainTransaction` object is passed to the `TransactionProcessor` which:
    a.  **Validates Confirmations**: It checks if the block containing the event has received a minimum number of confirmations (e.g., 12 blocks) by comparing the event's block number to the current latest block. This is a critical step to mitigate the risk of processing a transaction from a block that gets orphaned in a chain reorganization.
    b.  **Simulates Execution**: If confirmed, it logs a message simulating the successful minting of assets on the destination chain.

6.  **State Management**: After scanning a block range, the service updates its `last_processed_block` state in memory and saves it to `service_state.json`. This ensures that if the service is restarted, it can resume exactly where it left off.

## Usage Example

### 1. Prerequisites

-   Python 3.8+ and `pip`
-   Access to two Ethereum-compatible RPC endpoints (e.g., from [Infura](https://infura.io), [Alchemy](https://www.alchemy.com), or a local node). One for the source chain and one for the destination chain.

### 2. Installation

```bash
# Clone the repository
git clone https://github.com/your-username/miles.git
cd miles

# Install the required Python libraries
pip install -r requirements.txt
```

### 3. Configuration

Create a file named `.env` in the root of the project directory and populate it with your specific details. Use the following template:

```dotenv
# --- .env file ---

# RPC endpoint for the source chain (e.g., Ethereum Mainnet, Goerli, Sepolia)
SOURCE_CHAIN_RPC_URL="https://mainnet.infura.io/v3/YOUR_INFURA_PROJECT_ID"

# RPC endpoint for the destination chain (e.g., Polygon, Arbitrum)
DESTINATION_CHAIN_RPC_URL="https://polygon-mainnet.infura.io/v3/YOUR_INFURA_PROJECT_ID"

# Address of the bridge contract on the source chain to monitor for events
# Example using the USDC contract on Ethereum for demonstration
SOURCE_BRIDGE_CONTRACT_ADDRESS="0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48"

# The block number to start scanning from if no state file is found
START_BLOCK="18000000"

# ---- Optional Settings ----

# How often to check for new blocks (in seconds)
POLLING_INTERVAL_SECONDS=30

# Maximum number of blocks to scan in a single RPC request
BLOCK_PROCESSING_CHUNK_SIZE=1000

# Number of block confirmations required before processing a transaction
REQUIRED_CONFIRMATIONS=12
```

### 4. Running the Script

Execute the script from your terminal:

```bash
python script.py
```

### Expected Output

You will see log messages indicating the service's status, such as connecting to chains, fetching events, and processing transactions.

```
2023-10-27 14:30:00 - ConfigManager - INFO - Configuration loaded and validated successfully.
2023-10-27 14:30:01 - SourceChainConnector - INFO - Successfully connected to SourceChain at https://mainnet.infura.io/v3/...
2023-10-27 14:30:02 - DestinationChainConnector - INFO - Successfully connected to DestinationChain at https://polygon-mainnet.infura.io/v3/...
2023-10-27 14:30:02 - ContractEventHandler - INFO - Watching contract at 0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48
2023-10-27 14:30:02 - BridgeService - INFO - Bridge Event Listener Service initialized.
2023-10-27 14:30:02 - BridgeService - INFO - Loaded state from file. Resuming from block 18001000
2023-10-27 14:30:02 - BridgeService - INFO - Service started. Beginning to poll for events...
2023-10-27 14:30:05 - ContractEventHandler - INFO - Fetching 'DepositMade' events from block 18001001 to 18002000.
2023-10-27 14:30:08 - ContractEventHandler - INFO - Found 2 new 'DepositMade' events.
2023-10-27 14:30:08 - TransactionProcessor - INFO - Processing transaction: 0xabc123...
2023-10-27 14:30:09 - TransactionProcessor - INFO - Transaction 0xabc123... confirmed on source chain.
2023-10-27 14:30:09 - TransactionProcessor - INFO - Simulating execution for transaction 0xabc123... on destination chain.
2023-10-27 14:30:11 - TransactionProcessor - INFO - SIMULATION SUCCESS: Minted 1000000 of token 0x... for 0x... on chain 137.
...
```
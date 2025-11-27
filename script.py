import os
import time
import json
import logging
from typing import Dict, Any, List

import requests
from web3 import Web3
from web3.exceptions import BlockNotFound
from dotenv import load_dotenv

# --- Basic Configuration ---
load_dotenv()
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

# --- Constants ---
# This is a sample ABI for a typical bridge deposit event.
# In a real-world scenario, this would be the full contract ABI.
BRIDGE_CONTRACT_ABI = json.dumps([
    {
        "anonymous": False,
        "inputs": [
            {"indexed": True, "internalType": "address", "name": "sender", "type": "address"},
            {"indexed": True, "internalType": "address", "name": "token", "type": "address"},
            {"indexed": False, "internalType": "uint256", "name": "amount", "type": "uint256"},
            {"indexed": False, "internalType": "uint256", "name": "destinationChainId", "type": "uint256"},
            {"indexed": False, "internalType": "bytes32", "name": "transactionId", "type": "bytes32"}
        ],
        "name": "DepositMade",
        "type": "event"
    }
])

class ConfigManager:
    """Manages configuration loaded from environment variables."""
    def __init__(self):
        self.source_chain_rpc_url = os.getenv("SOURCE_CHAIN_RPC_URL")
        self.destination_chain_rpc_url = os.getenv("DESTINATION_CHAIN_RPC_URL")
        self.source_bridge_contract_address = os.getenv("SOURCE_BRIDGE_CONTRACT_ADDRESS")
        self.polling_interval_seconds = int(os.getenv("POLLING_INTERVAL_SECONDS", "30"))
        self.start_block = int(os.getenv("START_BLOCK", "0"))
        self.block_processing_chunk_size = int(os.getenv("BLOCK_PROCESSING_CHUNK_SIZE", "1000"))
        self.required_confirmations = int(os.getenv("REQUIRED_CONFIRMATIONS", "12"))

        self._validate()

    def _validate(self):
        """Ensures all necessary configuration variables are present."""
        required_vars = [
            "source_chain_rpc_url",
            "destination_chain_rpc_url",
            "source_bridge_contract_address"
        ]
        for var in required_vars:
            if not getattr(self, var):
                raise ValueError(f"Missing required environment variable: {var.upper()}")
        logging.info("Configuration loaded and validated successfully.")

class BlockchainConnector:
    """Handles the connection to a single blockchain node via Web3.py."""
    def __init__(self, rpc_url: str, chain_name: str):
        self.logger = logging.getLogger(f"{chain_name}Connector")
        self.rpc_url = rpc_url
        self.web3 = Web3(Web3.HTTPProvider(self.rpc_url))
        self.chain_name = chain_name
        self._test_connection()

    def _test_connection(self):
        """Tests the initial connection to the RPC endpoint."""
        try:
            if self.web3.is_connected():
                self.logger.info(f"Successfully connected to {self.chain_name} at {self.rpc_url}")
            else:
                raise ConnectionError(f"Failed to connect to {self.chain_name}.")
        except Exception as e:
            self.logger.error(f"Connection error for {self.chain_name}: {e}")
            raise

    def get_latest_block_number(self) -> int:
        """Fetches the most recent block number from the blockchain."""
        try:
            return self.web3.eth.block_number
        except Exception as e:
            self.logger.error(f"Could not fetch latest block from {self.chain_name}: {e}")
            return 0

class CrossChainTransaction:
    """A data class to represent a cross-chain transaction event."""
    def __init__(self, event_data: Dict[str, Any]):
        self.sender = event_data['args']['sender']
        self.token = event_data['args']['token']
        self.amount = event_data['args']['amount']
        self.destination_chain_id = event_data['args']['destinationChainId']
        self.transaction_id = event_data['args']['transactionId'].hex()
        self.source_tx_hash = event_data['transactionHash'].hex()
        self.block_number = event_data['blockNumber']

    def __str__(self) -> str:
        return (
            f"CrossChainTransaction(ID: {self.transaction_id}, "
            f"From: {self.sender}, Amount: {self.amount}, Token: {self.token}, "
            f"SourceTx: {self.source_tx_hash}, DstChain: {self.destination_chain_id})"
        )

class ContractEventHandler:
    """Listens for and fetches specific events from a given smart contract."""
    def __init__(self, connector: BlockchainConnector, contract_address: str, abi: str):
        self.logger = logging.getLogger("ContractEventHandler")
        self.web3 = connector.web3
        try:
            self.contract_address = self.web3.to_checksum_address(contract_address)
            self.contract = self.web3.eth.contract(address=self.contract_address, abi=abi)
            self.logger.info(f"Watching contract at {self.contract_address}")
        except ValueError as e:
            self.logger.error(f"Invalid contract address: {contract_address}. Error: {e}")
            raise

    def fetch_events(self, event_name: str, from_block: int, to_block: int) -> List[Dict[str, Any]]:
        """
        Fetches log entries for a specific event within a block range.
        Handles potential RPC provider limitations on query range.
        """
        self.logger.info(f"Fetching '{event_name}' events from block {from_block} to {to_block}.")
        try:
            event_filter = self.contract.events[event_name].create_filter(
                fromBlock=from_block,
                toBlock=to_block
            )
            events = event_filter.get_all_entries()
            if events:
                self.logger.info(f"Found {len(events)} new '{event_name}' events.")
            return events
        except BlockNotFound:
            self.logger.warning(f"Block range [{from_block}-{to_block}] not found. The chain might have re-orged.")
            return []
        except requests.exceptions.ReadTimeout:
             self.logger.error(f"RPC request timed out while fetching events from {from_block} to {to_block}.")
             return []
        except Exception as e:
            # This can happen if the block range is too large for the RPC provider
            self.logger.error(f"An error occurred while fetching events: {e}")
            return []

class TransactionProcessor:
    """
    Simulates the processing of a validated cross-chain transaction.
    In a real system, this component would be responsible for signing and broadcasting
    a transaction on the destination chain (e.g., to mint tokens).
    """
    def __init__(self, source_connector: BlockchainConnector, destination_connector: BlockchainConnector):
        self.logger = logging.getLogger("TransactionProcessor")
        self.source_connector = source_connector
        self.destination_connector = destination_connector

    def process_transaction(self, tx: CrossChainTransaction, required_confirmations: int) -> bool:
        """Processes a single cross-chain transaction."""
        self.logger.info(f"Processing transaction: {tx.transaction_id}")

        # Step 1: Simulate validation - Check for sufficient block confirmations
        if not self._has_sufficient_confirmations(tx, required_confirmations):
            self.logger.warning(f"Transaction {tx.transaction_id} does not have enough confirmations yet. Skipping.")
            return False
        
        self.logger.info(f"Transaction {tx.transaction_id} confirmed on source chain.")

        # Step 2: Simulate checking for replay attacks
        # In a real system, you would check a database or contract state to see if this tx ID was already processed.
        if self._is_already_processed(tx):
            self.logger.warning(f"Transaction {tx.transaction_id} has already been processed. Ignoring.")
            return True # Return True to mark as handled

        # Step 3: Simulate execution on the destination chain
        self.logger.info(f"Simulating execution for transaction {tx.transaction_id} on destination chain.")
        try:
            # This would be the part where you build, sign, and send a transaction
            # to the destination bridge contract to mint/release funds.
            time.sleep(2) # Simulate network latency
            self.logger.info(
                f"SIMULATION SUCCESS: Minted {tx.amount} of token {tx.token} for {tx.sender} "
                f"on chain {tx.destination_chain_id}."
            )
            # In a real scenario, you'd mark this transaction as processed in a persistent store.
            return True
        except Exception as e:
            self.logger.error(f"Failed to simulate execution for {tx.transaction_id}: {e}")
            return False

    def _has_sufficient_confirmations(self, tx: CrossChainTransaction, required_confirmations: int) -> bool:
        """Checks if the transaction's block has enough confirmations."""
        try:
            latest_block = self.source_connector.get_latest_block_number()
            confirmations = latest_block - tx.block_number
            return confirmations >= required_confirmations
        except Exception as e:
            self.logger.error(f"Could not check confirmations for {tx.transaction_id}: {e}")
            return False

    def _is_already_processed(self, tx: CrossChainTransaction) -> bool:
        """Simulates checking if a transaction has already been processed."""
        # This is a mock. In a real system, this would query a database or on-chain data.
        return False

class BridgeEventListenerService:
    """The main orchestrator service for the bridge event listener."""
    def __init__(self, config: ConfigManager):
        self.logger = logging.getLogger("BridgeService")
        self.config = config
        self.state = {"last_processed_block": self.config.start_block}
        self._load_state()

        self.source_connector = BlockchainConnector(config.source_chain_rpc_url, "SourceChain")
        self.destination_connector = BlockchainConnector(config.destination_chain_rpc_url, "DestinationChain")
        
        self.event_handler = ContractEventHandler(
            self.source_connector, 
            config.source_bridge_contract_address, 
            BRIDGE_CONTRACT_ABI
        )
        self.processor = TransactionProcessor(self.source_connector, self.destination_connector)
        self.logger.info("Bridge Event Listener Service initialized.")

    def _load_state(self):
        """Loads the last processed block from a state file, if it exists."""
        try:
            with open("service_state.json", "r") as f:
                self.state = json.load(f)
                self.logger.info(f"Loaded state from file. Resuming from block {self.state['last_processed_block']}")
        except FileNotFoundError:
            self.logger.info("No state file found. Starting from configured start_block.")
        except (json.JSONDecodeError, KeyError):
             self.logger.warning("State file is corrupted. Starting from configured start_block.")

    def _save_state(self):
        """Saves the current last processed block to a state file for persistence."""
        try:
            with open("service_state.json", "w") as f:
                json.dump(self.state, f)
        except Exception as e:
            self.logger.error(f"Could not save state to file: {e}")

    def run(self):
        """The main execution loop of the service."""
        self.logger.info("Service started. Beginning to poll for events...")
        while True:
            try:
                latest_block = self.source_connector.get_latest_block_number()
                if not latest_block:
                    self.logger.warning("Could not get latest block. Retrying in a moment...")
                    time.sleep(self.config.polling_interval_seconds)
                    continue

                from_block = self.state["last_processed_block"] + 1
                # Ensure we don't query past the latest block
                to_block = min(latest_block, from_block + self.config.block_processing_chunk_size - 1)

                if from_block > latest_block:
                    self.logger.info(f"No new blocks to process. Current block: {latest_block}. Waiting...")
                    time.sleep(self.config.polling_interval_seconds)
                    continue
                
                events = self.event_handler.fetch_events("DepositMade", from_block, to_block)

                for event in events:
                    try:
                        tx = CrossChainTransaction(event)
                        self.processor.process_transaction(tx, self.config.required_confirmations)
                    except (KeyError, TypeError) as e:
                        self.logger.error(f"Failed to parse event data: {event}. Error: {e}")
                        continue
                
                # Update state and save it
                self.state["last_processed_block"] = to_block
                self._save_state()
                
                # If we processed a full chunk, don't wait before fetching the next one
                if to_block - from_block + 1 < self.config.block_processing_chunk_size:
                     time.sleep(self.config.polling_interval_seconds)

            except KeyboardInterrupt:
                self.logger.info("Shutdown signal received. Saving state and exiting.")
                self._save_state()
                break
            except Exception as e:
                self.logger.critical(f"An unexpected critical error occurred in the main loop: {e}", exc_info=True)
                time.sleep(self.config.polling_interval_seconds * 2) # Longer sleep on critical failure

if __name__ == "__main__":
    try:
        config = ConfigManager()
        service = BridgeEventListenerService(config)
        service.run()
    except ValueError as e:
        logging.critical(f"Failed to initialize service due to configuration error: {e}")
    except Exception as e:
        logging.critical(f"Failed to start service: {e}", exc_info=True)

# @-internal-utility-start
def log_event_5511(event_name: str, level: str = "INFO"):
    """Logs a system event - added on 2025-11-27 15:44:22"""
    print(f"[{level}] - 2025-11-27 15:44:22 - Event: {event_name}")
# @-internal-utility-end


# @-internal-utility-start
def log_event_4300(event_name: str, level: str = "INFO"):
    """Logs a system event - added on 2025-11-27 15:44:58"""
    print(f"[{level}] - 2025-11-27 15:44:58 - Event: {event_name}")
# @-internal-utility-end

